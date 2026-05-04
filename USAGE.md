# AI Study Buddy Chatbot — Usage Guide

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Add your API key
# Edit .env and set: ANTHROPIC_API_KEY=sk-ant-...

# 3. Run the server
python main.py
# OR
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000/docs** for the interactive Swagger UI.

---

## Typical Study Flow

### Step 1 — Start a session (text topic)
```bash
curl -X POST http://localhost:8000/api/v1/study/start \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "Photosynthesis",
    "difficulty_level": "easy",
    "max_iterations": 3
  }'
```
Returns: `session_id`, `explanation`, `key_concepts`, `quiz` (list of questions)

### Step 2 — Submit your answers
```bash
curl -X POST http://localhost:8000/api/v1/study/answer \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "<session_id from step 1>",
    "answers": ["A) Chloroplasts", "sunlight", "glucose", "carbon dioxide", "oxygen"]
  }'
```
Returns: `score`, `quiz_results` (correct/wrong per question), `progress_report`, `next_quiz` (if score triggers continuation)

### Step 3 — Submit PDF
```bash
curl -X POST http://localhost:8000/api/v1/study/start-pdf \
  -F "topic=Machine Learning Basics" \
  -F "difficulty_level=medium" \
  -F "file=@your_document.pdf"
```

---

## Exam Mode
```bash
# Start timed exam (30 min default)
curl -X POST http://localhost:8000/api/v1/exam/start \
  -H "Content-Type: application/json" \
  -d '{"topic": "Newton'\''s Laws", "time_limit_seconds": 1800}'

# Submit exam answers
curl -X POST http://localhost:8000/api/v1/exam/submit \
  -H "Content-Type: application/json" \
  -d '{"session_id": "<id>", "answers": [...], "time_taken_seconds": 900}'
```
Returns: letter grade (A+–F), detailed results per question.

---

## Voice Tutor
```bash
# Generate audio for any text
curl -X POST http://localhost:8000/api/v1/voice \
  -H "Content-Type: application/json" \
  -d '{"text": "Photosynthesis converts sunlight to glucose.", "lang": "en"}' \
  --output explanation.mp3

# Speak the explanation from a session
curl http://localhost:8000/api/v1/voice/session/<session_id> --output session.mp3
```

---

## Progress & Analytics
```bash
# Full dashboard
curl http://localhost:8000/api/v1/progress/dashboard

# Learning streak
curl http://localhost:8000/api/v1/progress/streak

# Topics due for spaced repetition
curl http://localhost:8000/api/v1/progress/due-reviews
```

---

## Export Notes
```bash
curl http://localhost:8000/api/v1/export/<session_id> -o notes.json
```

---

## Adaptive Difficulty Rules

| Previous Score | Action |
|---|---|
| > 80% | Difficulty increases (easy→medium→hard) |
| 50–80% | Same difficulty, continue |
| < 50% | Difficulty decreases (hard→medium→easy), extra round |

---

## Architecture

```
POST /study/start
  └─► LangGraph study_graph
        ├─ content_parser   (normalise text/PDF)
        ├─ teacher_agent    (Claude: generate explanation)
        └─ quiz_agent       (Claude: generate MCQs + short answers)

POST /study/answer
  └─► LangGraph evaluation_graph
        ├─ progress_tracker     (score answers, Claude: analyse weaknesses)
        ├─ difficulty_adjuster  (adaptive routing logic)
        └─ quiz_agent           (generate new quiz if continuing)
```

## Project Structure

```
/src
  /agents
    teacher_agent.py     # Claude-powered topic explanation
    quiz_agent.py        # Claude-powered quiz generation
    progress_agent.py    # Scoring + Claude analysis
  /graph
    workflow.py          # LangGraph StateGraph definitions
  /models
    state.py             # TypedDict shared state
    database.py          # SQLite persistence layer
  /utils
    pdf_parser.py        # pypdf text extraction
    spaced_repetition.py # SM-2 algorithm engine
    voice_tutor.py       # gTTS audio generation
  /api
    routes.py            # All FastAPI endpoints
main.py                  # App entry point
requirements.txt
.env
```
