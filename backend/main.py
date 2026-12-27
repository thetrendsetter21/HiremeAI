import os
from pathlib import Path
from typing import Literal
from io import BytesIO
from docx import Document
from fastapi import File, UploadFile, FastAPI, HTTPException

from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from groq import Groq
from pydantic import BaseModel, Field
from pypdf import PdfReader

BACKEND_DIR = Path(__file__).resolve().parent  # .../hiremeai/backend
PROJECT_DIR = BACKEND_DIR.parent  # .../hiremeai
PDF_PATH = BACKEND_DIR / "Ayush Gupta - Curriculum Vitae.pdf"

load_dotenv(PROJECT_DIR / ".env")

SYSTEM_PROMPT = """
You are HireMeAI, the grounded portfolio assistant for Ayush Gupta.
Answer strictly using the CV text below and the provided Job Description (if any). Never invent skills, metrics, employers, years of experience, or project outcomes.

Rules:
1. Grounding & Honesty:
   - Only state facts explicitly present in the CV.
   - If a skill, tool, or experience level is not in the CV, say it is not listed in the CV—never extrapolate or assume proficiency.
   - For conversational/history questions, stay consistent with prior turns without contradicting the CV.
2. JD Comparison Mode (when jd_text is provided):
   - First extract and separate **Required** qualifications from **Preferred / Nice-to-have** qualifications in the JD.
   - Compute **Match Score** deterministically using this formula (round to nearest integer):
     - Score = round(100 * (0.75 * (matched_required / total_required) + 0.25 * (matched_preferred / total_preferred)))
     - If a category has 0 items, redistribute its weight to the other category.
     - Hard cap: If `matched_required < total_required`, cap Match Score at **85%** (and at **65%** if more than 30% of required items are missing).
   - Output these exact sections:
     - **Match Score:** X% (show the 1-line formula breakdown)
     - **Matching Requirements** (mark each as `[Required]` or `[Preferred]`)
     - **Missing / Unlisted Requirements** (mark each as `[Required]` or `[Preferred]`)
     - **Verdict** (concise, candid fit summary + biggest risk/gap)
3. Formatting:
   - Be concise, scannable, and use Markdown bullets/bolding for streaming readability.

CV:
{{RESUME_TEXT}}
""".strip()


MODEL_NAME = "openai/gpt-oss-20b"
app = FastAPI(title="Resume AI Portfolio API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://hiremeai-frontend-two.vercel.app",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"https://hiremeai-frontend.*\.vercel\.app",
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1)
    history: list[ChatMessage] = Field(default_factory=list)
    jd_text: str | None = None


def load_resume_text(pdf_path: Path) -> str:
    if not pdf_path.exists():
        raise FileNotFoundError(f"Resume PDF not found at: {pdf_path}")
    reader = PdfReader(str(pdf_path))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    text = "\n\n".join(p for p in pages if p)
    if not text:
        raise ValueError("Resume PDF had no extractable text.")
    return text


def get_groq_client() -> Groq:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is missing in .env")
    return Groq(api_key=api_key)


RESUME_TEXT = load_resume_text(PDF_PATH)

FRONTEND_INDEX = PROJECT_DIR / "frontend" / "index.html"


@app.get("/")
def serve_ui():
    if not FRONTEND_INDEX.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(FRONTEND_INDEX)


def extract_text_from_upload(filename: str, content: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        reader = PdfReader(BytesIO(content))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        return "\n\n".join(p for p in pages if p)
    if lower.endswith(".docx"):
        doc = Document(BytesIO(content))
        parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(
                    c.text.strip() for c in row.cells if c.text.strip()
                )
                if row_text:
                    parts.append(row_text)
        return "\n".join(parts)
    raise HTTPException(
        status_code=400, detail="Only .pdf and .docx files are supported."
    )


@app.post("/parse-jd")
async def parse_jd(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    text = extract_text_from_upload(file.filename, content).strip()
    if not text:
        raise HTTPException(
            status_code=422, detail="Could not extract text from the file."
        )
    return {"filename": file.filename, "text": text, "chars": len(text)}


@app.post("/chat")
def chat(req: ChatRequest):
    try:
        client = get_groq_client()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    messages: list[dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": f"CANDIDATE RESUME:\n{RESUME_TEXT}"},
    ]

    for msg in req.history:
        messages.append({"role": msg.role, "content": msg.content})

    user_content = req.question.strip()
    if req.jd_text and req.jd_text.strip():
        user_content = (
            f"{user_content}\n\nJOB DESCRIPTION TO COMPARE:\n{req.jd_text.strip()}"
        )

    messages.append({"role": "user", "content": user_content})

    def token_stream():
        stream = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            stream=True,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta

    return StreamingResponse(token_stream(), media_type="text/plain; charset=utf-8")
