# HireMeAI — Grounded AI Portfolio Assistant

HireMeAI is an AI portfolio assistant built for **Ayush Gupta** that answers questions strictly from `Ayush Gupta - Curriculum Vitae.pdf`, supports streaming chat with conversation history, parses uploaded `.pdf`/`.docx` job descriptions, and evaluates candidate-role fit using a deterministic weighted match formula.

**Live Demo:** [https://ask-ayush-ai.onrender.com/](https://ask-ayush-ai.onrender.com/)

## Key Features
- **Strict CV Grounding:** Answers using the extracted resume text and declines to guess or extrapolate unlisted skills, tools, or metrics.
- **Streaming Chat + Memory:** Streams responses from FastAPI (`POST /chat`) while preserving prior conversation turns.
- **Job Description Comparison:** Separates **Required** vs. **Preferred / Nice-to-have** qualifications, applies required-item match caps, and outputs a structured Match Score, matching items, missing items, and verdict.
- **JD File Parsing:** Extracts text from `.pdf` and `.docx` uploads (`POST /parse-jd`) via `pypdf` and `python-docx`.
- **Single-Service Hosting:** Serves the static chat UI from `frontend/index.html` at `/` alongside the API.

## Tech Stack
- **Backend:** FastAPI, Uvicorn, Pydantic, `python-dotenv`
- **LLM:** Groq API (`openai/gpt-oss-20b`)
- **Document Parsing:** `pypdf`, `python-docx`
- **Frontend:** HTML (`frontend/index.html`)
- **Package & Environment Management:** `uv` (`pyproject.toml`, `uv.lock`)
- **Deployment:** Render Web Service (Singapore / `ap-southeast-1`)

## Repository Structure
```text
hiremeai/
├── backend/
│   ├── main.py
│   └── Ayush Gupta - Curriculum Vitae.pdf
├── frontend/
│   └── index.html
├── .gitignore
├── pyproject.toml
└── uv.lock
## Deployment (Split Architecture)

HireMeAI uses a decoupled deployment so the static UI and Python API scale independently:

- **Frontend (Vercel):** `https://hiremeai-frontend-two.vercel.app` (Root Directory: `frontend`, Preset: `Other`, serving `index.html`)
- **Backend (Render):** `https://ayush-ask-ai.onrender.com` (FastAPI + Uvicorn + Groq API, exposing `/chat` and `/parse-jd`)

### How They Connect
- `backend/main.py` configures `CORSMiddleware` to allow the Vercel frontend origin.
- `frontend/index.html` sets `API_BASE` to `https://ayush-ask-ai.onrender.com` for both `/chat` (streaming) and `/parse-jd` (PDF/DOCX extraction).

### Render Free-Tier Notes
- Free web services spin down after 15 minutes of inactivity and can take around a minute to spin back up on the next request.
- Keep `.env` out of Git and set `GROQ_API_KEY` in the Render environment settings.
