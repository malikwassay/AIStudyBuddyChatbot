# 🎓 AI Study Buddy Chatbot

> A production-ready multi-agent adaptive learning system built with **LangGraph**, **Claude AI**, and **FastAPI**.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🧠 Multi-Agent System | Teacher, Quiz, and Progress Tracker agents orchestrated via LangGraph |
| 📚 Adaptive Learning | Difficulty auto-adjusts based on your quiz performance |
| 🔁 Spaced Repetition | SM-2 algorithm schedules topic reviews at optimal intervals |
| 📄 PDF Support | Upload any PDF and the system extracts + teaches from it |
| 🎤 Voice Tutor | Converts explanations to spoken MP3 audio |
| 🧾 Exam Mode | Timed, hard-difficulty exams with letter-grade scoring (A+–F) |
| 📊 Learning Dashboard | Accuracy trends, weak topics, study streaks |
| 📤 Export Notes | Download session notes as JSON |

---

## 🧠 Multi-Agent Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    LangGraph Workflow                    │
│                                                         │
│  PHASE 1 ─ Study Start                                  │
│  ─────────────────────                                  │
│  START → Content Parser → Teacher Agent → Quiz Agent    │
│                                                         │
│  PHASE 2 ─ Answer Evaluation                            │
│  ────────────────────────                               │
│  START → Progress Tracker → Difficulty Adjuster         │
│               ↓                    ↓                    │
│          [Quiz Agent]           [END]                   │
│       (if continuing)      (if done)                    │
└─────────────────────────────────────────────────────────┘
```

### Agent Responsibilities

#### 🎓 Teacher Agent
- Converts raw topic text or PDF content into simplified explanations
- Adjusts vocabulary and depth based on difficulty level (`easy / medium / hard`)
- Highlights key concepts and real-world examples

#### 🧠 Quiz Agent
- Generates **MCQs** and **short-answer** questions strictly from the explanation
- Never produces random, context-free questions
- Adapts question count and complexity per difficulty level

#### 📊 Progress Tracker Agent
- Scores answers with flexible matching (case-insensitive, MCQ letter matching)
- Calls Claude to identify weak sub-topics and improvement trends
- Returns actionable recommendations

---

## 🔁 Adaptive Difficulty Rules

| Previous Score | Action |
|---|---|
| **> 80%** | Increase difficulty (easy → medium → hard) |
| **50 – 80%** | Keep same level, continue |
| **< 50%** | Lower difficulty, add another round |

---

## 📂 Project Structure

```
AI Study Buddy Chatbot/
├── main.py                      # FastAPI app entry point
├── requirements.txt
├── .env                         # Your API key goes here
├── .env.example
├── USAGE.md                     # curl examples for every endpoint
└── src/
    ├── models/
    │   ├── state.py             # StudyState TypedDict (shared LangGraph state)
    │   └── database.py          # SQLite: sessions, quiz attempts, streaks
    ├── agents/
    │   ├── teacher_agent.py     # Claude-powered explanation generator
    │   ├── quiz_agent.py        # Claude-powered adaptive quiz generator
    │   └── progress_agent.py    # Scoring engine + Claude weakness analysis
    ├── graph/
    │   └── workflow.py          # LangGraph StateGraph definitions (3 graphs)
    ├── utils/
    │   ├── pdf_parser.py        # pypdf text extraction
    │   ├── spaced_repetition.py # SM-2 algorithm engine
    │   └── voice_tutor.py       # gTTS audio generation
    └── api/
        └── routes.py            # All 14 FastAPI endpoints
```

---

## ⚙️ Tech Stack

| Layer | Technology |
|---|---|
| LLM | [Anthropic Claude](https://www.anthropic.com/) (`claude-sonnet-4-6`) |
| Agent Orchestration | [LangGraph](https://github.com/langchain-ai/langgraph) |
| API Framework | [FastAPI](https://fastapi.tiangolo.com/) |
| PDF Parsing | [pypdf](https://pypdf.readthedocs.io/) |
| Voice Synthesis | [gTTS](https://gtts.readthedocs.io/) |
| Database | SQLite (built-in) |
| Runtime | Python 3.11+ |

---

## 🚀 Quick Start

### 1. Clone & Install

```bash
git clone <your-repo-url>
cd "AI Study Buddy Chatbot"
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Open .env and set your key:
# ANTHROPIC_API_KEY=sk-ant-...
```

### 3. Run the Server

```bash
python main.py
# OR
uvicorn main:app --reload --port 8000
```

### 4. Open the Interactive Docs

```
http://localhost:8000/docs
```

---

## 🔌 API Reference

### Study Session

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/study/start` | Start a session with a text topic |
| `POST` | `/api/v1/study/start-pdf` | Start a session by uploading a PDF |
| `POST` | `/api/v1/study/answer` | Submit answers — get score + next quiz |
| `GET` | `/api/v1/study/session/{id}` | Inspect full session state |
| `GET` | `/api/v1/study/sessions` | List recent sessions |

### Progress & Analytics

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/progress/dashboard` | Accuracy, streaks, weak topics |
| `GET` | `/api/v1/progress/streak` | Daily learning streak |
| `GET` | `/api/v1/progress/due-reviews` | Topics due for spaced repetition |
| `GET` | `/api/v1/progress/schedule` | Full SM-2 review schedule |

### Voice, Exam & Export

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/voice` | Convert any text to MP3 |
| `POST` | `/api/v1/voice/session/{id}` | Speak the session explanation |
| `POST` | `/api/v1/exam/start` | Start a timed exam (hard mode) |
| `POST` | `/api/v1/exam/submit` | Submit exam → letter grade |
| `GET` | `/api/v1/export/{id}` | Download session notes as JSON |

---

## 📋 Example Workflow

### Step 1 — Start a Study Session

```bash
curl -X POST http://localhost:8000/api/v1/study/start \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "Photosynthesis",
    "difficulty_level": "easy",
    "max_iterations": 3
  }'
```

**Response:**
```json
{
  "session_id": "abc123...",
  "explanation": "Photosynthesis is how plants make their own food...",
  "key_concepts": ["chloroplasts", "sunlight", "glucose", "carbon dioxide"],
  "quiz": [
    {
      "id": "q1",
      "type": "mcq",
      "question": "Where does photosynthesis take place?",
      "options": ["A) Mitochondria", "B) Chloroplasts", "C) Nucleus", "D) Ribosomes"],
      "correct_answer": "B) Chloroplasts"
    }
  ]
}
```

### Step 2 — Submit Answers

```bash
curl -X POST http://localhost:8000/api/v1/study/answer \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "abc123...",
    "answers": ["B) Chloroplasts", "sunlight", "glucose"]
  }'
```

**Response:**
```json
{
  "score": 66.7,
  "difficulty_level": "easy",
  "should_continue": true,
  "progress_report": {
    "accuracy": "66.7%",
    "weak_topics": ["light reactions"],
    "trend": "stable",
    "recommendations": ["Review the light-dependent reactions"]
  },
  "spaced_repetition": {
    "next_review": "2026-05-08",
    "interval_days": 6
  },
  "next_quiz": [...]
}
```

### Step 3 — Upload a PDF

```bash
curl -X POST http://localhost:8000/api/v1/study/start-pdf \
  -F "topic=Machine Learning Basics" \
  -F "difficulty_level=medium" \
  -F "file=@ml_textbook.pdf"
```

### Step 4 — Voice Tutor

```bash
curl -X POST http://localhost:8000/api/v1/voice/session/abc123 \
  --output explanation.mp3
```

### Step 5 — Take an Exam

```bash
# Start a 30-minute timed exam
curl -X POST http://localhost:8000/api/v1/exam/start \
  -H "Content-Type: application/json" \
  -d '{"topic": "Photosynthesis", "time_limit_seconds": 1800}'

# Submit answers
curl -X POST http://localhost:8000/api/v1/exam/submit \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "...",
    "answers": ["B) Chloroplasts", "sunlight", "glucose"],
    "time_taken_seconds": 720
  }'
```

**Response includes letter grade:**
```json
{
  "grade": "B",
  "score": 75.0,
  "correct_answers": 3,
  "total_questions": 4
}
```

---

## 🔁 Spaced Repetition (SM-2)

The system uses the **SuperMemo 2 (SM-2)** algorithm to schedule topic reviews:

- After each session, the engine calculates the optimal next review date
- Topics where you scored **low** are reviewed sooner
- Topics where you scored **high** are reviewed later (up to weeks apart)
- Check your review queue: `GET /api/v1/progress/due-reviews`

---

## 📊 Shared State Schema

```python
{
  "session_id": "uuid",
  "topic": "Photosynthesis",
  "content": "raw text or PDF extract",
  "explanation": "teacher agent output",
  "key_concepts": ["concept1", "concept2"],
  "quiz_questions": [...],
  "user_answers": [...],
  "score": 75.0,
  "difficulty_level": "medium",
  "progress_history": [...],
  "weak_topics": ["light reactions"],
  "accuracy_trend": [60.0, 75.0],
  "spaced_repetition_schedule": {...},
  "exam_mode": false,
  "exam_time_limit": 0,
  "should_continue": true,
  "iteration_count": 1,
  "max_iterations": 3
}
```

---

## 📤 Final Output Format

```json
{
  "explanation": "...",
  "quiz": [...],
  "score": 75.0,
  "difficulty_level": "medium",
  "progress_report": {
    "accuracy": "75.0%",
    "weak_topics": ["light reactions"],
    "trend": "improving",
    "recommendations": ["Review light-dependent reactions"]
  }
}
```

---

## 🔑 Environment Variables

| Variable | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | *(required)* | Your Anthropic API key |
| `MODEL_NAME` | `claude-sonnet-4-6` | Claude model to use |
| `MAX_TOKENS` | `4096` | Max tokens per LLM response |
| `DATABASE_PATH` | `./study_buddy.db` | SQLite database file path |
| `AUDIO_DIR` | `./audio_files` | Directory for generated MP3s |
| `EXPORTS_DIR` | `./exports` | Directory for exported JSON notes |

---

## 🛡️ Production Notes

- **Prompt Caching** — All Claude API calls use `cache_control: ephemeral` on system prompts to reduce latency and cost on repeated calls
- **Database** — SQLite is used for development; swap `DATABASE_PATH` to a shared volume in production or migrate to PostgreSQL
- **Voice** — gTTS requires internet access; results are cached by content hash to avoid duplicate calls
- **Sessions** — Active session state is persisted to SQLite between Phase 1 and Phase 2 API calls
- **CORS** — Configured to allow all origins by default; restrict in production

---

## 📄 License

MIT License — free for personal and commercial use.

---

## 👤 Author

**Wassay Haider**

---

*Built with Claude AI + LangGraph + FastAPI*
