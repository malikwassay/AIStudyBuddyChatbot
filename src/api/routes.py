"""
FastAPI Routes for AI Study Buddy
──────────────────────────────────
Endpoints:
  POST   /study/start              – Start a study session (Phase 1)
  POST   /study/answer             – Submit answers (Phase 2)
  GET    /study/session/{id}       – Get session state
  GET    /study/sessions           – List recent sessions
  GET    /progress/dashboard       – Global learning analytics
  GET    /progress/streak          – Learning streak info
  GET    /progress/due-reviews     – Topics due for spaced repetition
  GET    /progress/schedule        – Full spaced repetition schedule
  POST   /voice                    – Generate voice explanation
  POST   /exam/start               – Start a timed exam session
  POST   /exam/submit              – Submit exam answers
  GET    /export/{session_id}      – Export session notes as JSON
"""

import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from ..models.state import StudyState
from ..models.database import (
    save_session,
    load_session,
    list_sessions,
    log_quiz_attempt,
    record_study_day,
    get_streak,
    get_due_reviews,
    get_all_progress,
    get_weak_topics,
)
from ..graph.workflow import study_graph, evaluation_graph, exam_graph
from ..utils.pdf_parser import parse_pdf_bytes, parse_text
from ..utils.spaced_repetition import SpacedRepetitionEngine
from ..utils.voice_tutor import generate_voice_explanation

router = APIRouter()
sr_engine = SpacedRepetitionEngine()
EXPORTS_DIR = Path(os.getenv("EXPORTS_DIR", "./exports"))
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ─── Request / Response Models ────────────────────────────────────────────────

class StudyStartRequest(BaseModel):
    topic: str = Field(..., description="Topic to study")
    text_content: Optional[str] = Field(None, description="Optional extra text content")
    difficulty_level: str = Field("easy", pattern="^(easy|medium|hard)$")
    max_iterations: int = Field(3, ge=1, le=10)


class AnswerSubmitRequest(BaseModel):
    session_id: str
    answers: List[str] = Field(..., description="Ordered list of answers matching quiz questions")


class VoiceRequest(BaseModel):
    text: str = Field(..., max_length=10000)
    lang: str = Field("en", max_length=5)
    slow: bool = False


class ExamStartRequest(BaseModel):
    topic: str
    text_content: Optional[str] = None
    time_limit_seconds: int = Field(1800, ge=60, le=10800, description="Default 30 min")


class ExamSubmitRequest(BaseModel):
    session_id: str
    answers: List[str]
    time_taken_seconds: int = Field(..., ge=0)


# ─── Helper ──────────────────────────────────────────────────────────────────

def _make_initial_state(
    session_id: str,
    topic: str,
    content: str,
    difficulty: str,
    max_iterations: int,
    exam_mode: bool = False,
    exam_time_limit: int = 0,
) -> StudyState:
    return StudyState(
        session_id=session_id,
        topic=topic,
        content=content,
        explanation="",
        key_concepts=[],
        quiz_questions=[],
        user_answers=[],
        score=-1.0,
        difficulty_level=difficulty,
        progress_history=[],
        weak_topics=[],
        accuracy_trend=[],
        spaced_repetition_schedule={},
        exam_mode=exam_mode,
        exam_time_limit=exam_time_limit,
        should_continue=True,
        iteration_count=0,
        max_iterations=max_iterations,
        error=None,
        current_node="start",
    )


# ─── Phase 1: Start session ───────────────────────────────────────────────────

@router.post("/study/start", summary="Start a study session")
async def start_study(request: StudyStartRequest):
    session_id = str(uuid.uuid4())
    content = parse_text(request.text_content or request.topic)

    initial_state = _make_initial_state(
        session_id=session_id,
        topic=request.topic,
        content=content,
        difficulty=request.difficulty_level,
        max_iterations=request.max_iterations,
    )

    result: StudyState = study_graph.invoke(initial_state)

    save_session(session_id, request.topic, result["difficulty_level"], dict(result))

    return {
        "session_id": session_id,
        "topic": request.topic,
        "difficulty_level": result["difficulty_level"],
        "explanation": result["explanation"],
        "key_concepts": result["key_concepts"],
        "quiz": result["quiz_questions"],
        "quiz_count": len(result["quiz_questions"]),
    }


@router.post("/study/start-pdf", summary="Start a study session with a PDF")
async def start_study_pdf(
    topic: str = Form(...),
    difficulty_level: str = Form("easy"),
    max_iterations: int = Form(3),
    file: UploadFile = File(...),
):
    pdf_bytes = await file.read()
    content = parse_pdf_bytes(pdf_bytes)
    session_id = str(uuid.uuid4())

    initial_state = _make_initial_state(
        session_id=session_id,
        topic=topic,
        content=content,
        difficulty=difficulty_level,
        max_iterations=max_iterations,
    )

    result: StudyState = study_graph.invoke(initial_state)
    save_session(session_id, topic, result["difficulty_level"], dict(result))

    return {
        "session_id": session_id,
        "topic": topic,
        "difficulty_level": result["difficulty_level"],
        "explanation": result["explanation"],
        "key_concepts": result["key_concepts"],
        "quiz": result["quiz_questions"],
        "quiz_count": len(result["quiz_questions"]),
        "pdf_chars_extracted": len(content),
    }


# ─── Phase 2: Submit answers ──────────────────────────────────────────────────

@router.post("/study/answer", summary="Submit quiz answers and get feedback")
async def submit_answers(request: AnswerSubmitRequest):
    state = load_session(request.session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")

    state["user_answers"] = request.answers

    result: StudyState = evaluation_graph.invoke(state)

    # Persist quiz attempt logs
    quiz_results = result.pop("_quiz_results", [])
    analysis = result.pop("_analysis", {})

    for r in quiz_results:
        log_quiz_attempt(
            session_id=request.session_id,
            question_id=r["question_id"],
            question_text=r["question"],
            user_answer=r["user_answer"],
            correct_answer=r["correct_answer"],
            is_correct=r["is_correct"],
            difficulty=r["difficulty"],
            topic=r["topic"],
        )

    # Update spaced repetition schedule
    sr_item = sr_engine.record_session(
        topic=state["topic"],
        score_pct=result["score"],
        total_questions=len(quiz_results),
        correct_count=sum(1 for r in quiz_results if r["is_correct"]),
    )
    result["spaced_repetition_schedule"] = {state["topic"]: sr_item}

    record_study_day(result["score"])
    save_session(request.session_id, state["topic"], result["difficulty_level"], result)

    response = {
        "session_id": request.session_id,
        "score": result["score"],
        "difficulty_level": result["difficulty_level"],
        "should_continue": result.get("should_continue", False),
        "iteration": result.get("iteration_count", 1),
        "quiz_results": quiz_results,
        "progress_report": {
            "accuracy": f"{result['score']:.1f}%",
            "weak_topics": result.get("weak_topics", []),
            "trend": analysis.get("trend", "stable"),
            "recommendations": analysis.get("recommendations", []),
            "insight": analysis.get("insight", ""),
        },
        "spaced_repetition": {
            "next_review": sr_item["next_review"],
            "interval_days": sr_item["interval"],
        },
    }

    if result.get("should_continue") and result.get("quiz_questions"):
        response["next_quiz"] = result["quiz_questions"]

    return response


# ─── Session management ───────────────────────────────────────────────────────

@router.get("/study/session/{session_id}", summary="Get full session state")
async def get_session(session_id: str):
    state = load_session(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return state


@router.get("/study/sessions", summary="List recent study sessions")
async def get_sessions():
    return list_sessions()


# ─── Progress & analytics ─────────────────────────────────────────────────────

@router.get("/progress/dashboard", summary="Global learning analytics")
async def get_dashboard():
    all_progress = get_all_progress()
    weak_topics = get_weak_topics()
    streak = get_streak()
    due = get_due_reviews()

    total_topics = len(all_progress)
    avg_accuracy = (
        round(
            sum(
                100.0 * p["correct_attempts"] / p["total_attempts"]
                for p in all_progress
                if p["total_attempts"] > 0
            )
            / max(total_topics, 1),
            1,
        )
        if all_progress
        else 0.0
    )

    return {
        "summary": {
            "total_topics_studied": total_topics,
            "average_accuracy": f"{avg_accuracy}%",
            "current_streak": streak["current_streak"],
            "longest_streak": streak["longest_streak"],
            "total_study_days": streak["total_days"],
            "topics_due_for_review": len(due),
        },
        "weak_topics": weak_topics,
        "all_progress": all_progress,
        "due_reviews": due,
    }


@router.get("/progress/streak", summary="Learning streak info")
async def get_streak_info():
    return get_streak()


@router.get("/progress/due-reviews", summary="Topics due for spaced repetition review")
async def get_due_review_topics():
    return {"due_topics": get_due_reviews()}


@router.get("/progress/schedule", summary="Full spaced repetition schedule")
async def get_spaced_repetition_schedule():
    return {"schedule": get_all_progress()}


# ─── Voice Tutor ──────────────────────────────────────────────────────────────

@router.post("/voice", summary="Generate audio explanation (MP3)")
async def voice_explanation(request: VoiceRequest):
    try:
        audio_path = generate_voice_explanation(
            text=request.text,
            lang=request.lang,
            slow=request.slow,
        )
        if audio_path is None:
            raise HTTPException(status_code=500, detail="Audio generation failed")
        return FileResponse(
            str(audio_path),
            media_type="audio/mpeg",
            filename=audio_path.name,
        )
    except ImportError as e:
        raise HTTPException(status_code=501, detail=str(e))


@router.post("/voice/session/{session_id}", summary="Speak the explanation for a session")
async def voice_session_explanation(session_id: str, lang: str = "en"):
    state = load_session(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")

    explanation = state.get("explanation", "")
    if not explanation:
        raise HTTPException(status_code=400, detail="No explanation found in session")

    try:
        audio_path = generate_voice_explanation(text=explanation, lang=lang)
        return FileResponse(str(audio_path), media_type="audio/mpeg", filename=audio_path.name)
    except ImportError as e:
        raise HTTPException(status_code=501, detail=str(e))


# ─── Exam Mode ────────────────────────────────────────────────────────────────

@router.post("/exam/start", summary="Start a timed exam session")
async def start_exam(request: ExamStartRequest):
    session_id = str(uuid.uuid4())
    content = parse_text(request.text_content or request.topic)

    initial_state = _make_initial_state(
        session_id=session_id,
        topic=request.topic,
        content=content,
        difficulty="hard",
        max_iterations=1,
        exam_mode=True,
        exam_time_limit=request.time_limit_seconds,
    )

    result: StudyState = exam_graph.invoke(initial_state)
    save_session(session_id, request.topic, "hard", dict(result))

    return {
        "session_id": session_id,
        "topic": request.topic,
        "exam_mode": True,
        "time_limit_seconds": request.time_limit_seconds,
        "total_questions": len(result["quiz_questions"]),
        "quiz": result["quiz_questions"],
        "started_at": datetime.utcnow().isoformat(),
        "note": "Submit your answers to /exam/submit before the time limit expires.",
    }


@router.post("/exam/submit", summary="Submit exam answers and get graded report")
async def submit_exam(request: ExamSubmitRequest):
    state = load_session(request.session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if not state.get("exam_mode"):
        raise HTTPException(status_code=400, detail="This session is not an exam session")

    # Check time limit
    time_limit = state.get("exam_time_limit", 0)
    if time_limit and request.time_taken_seconds > time_limit:
        overtime = request.time_taken_seconds - time_limit
        note = f"Submitted {overtime}s over the time limit."
    else:
        note = "Submitted within time limit."

    state["user_answers"] = request.answers
    result: StudyState = evaluation_graph.invoke(state)

    quiz_results = result.pop("_quiz_results", [])
    analysis = result.pop("_analysis", {})

    for r in quiz_results:
        log_quiz_attempt(
            session_id=request.session_id,
            question_id=r["question_id"],
            question_text=r["question"],
            user_answer=r["user_answer"],
            correct_answer=r["correct_answer"],
            is_correct=r["is_correct"],
            difficulty=r["difficulty"],
            topic=r["topic"],
        )

    record_study_day(result["score"])
    save_session(request.session_id, state["topic"], "hard", result)

    correct = sum(1 for r in quiz_results if r["is_correct"])
    total = len(quiz_results)
    grade_map = [
        (90, "A+"), (80, "A"), (70, "B"), (60, "C"), (50, "D"), (0, "F")
    ]
    grade = next(g for threshold, g in grade_map if result["score"] >= threshold)

    return {
        "session_id": request.session_id,
        "exam_mode": True,
        "grade": grade,
        "score": result["score"],
        "correct_answers": correct,
        "total_questions": total,
        "time_taken_seconds": request.time_taken_seconds,
        "time_limit_seconds": time_limit,
        "note": note,
        "detailed_results": quiz_results,
        "analysis": {
            "weak_topics": analysis.get("weak_topics", []),
            "strength_topics": analysis.get("strength_topics", []),
            "recommendations": analysis.get("recommendations", []),
            "insight": analysis.get("insight", ""),
        },
    }


# ─── Export Notes ─────────────────────────────────────────────────────────────

@router.get("/export/{session_id}", summary="Export session notes as JSON file")
async def export_session(session_id: str):
    state = load_session(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")

    export_data = {
        "exported_at": datetime.utcnow().isoformat(),
        "session_id": session_id,
        "topic": state.get("topic"),
        "difficulty_level": state.get("difficulty_level"),
        "explanation": state.get("explanation"),
        "key_concepts": state.get("key_concepts", []),
        "score": state.get("score"),
        "weak_topics": state.get("weak_topics", []),
        "quiz_questions": [
            {
                "question": q["question"],
                "type": q["type"],
                "correct_answer": q["correct_answer"],
                "explanation": q["explanation"],
            }
            for q in state.get("quiz_questions", [])
        ],
        "progress_history": state.get("progress_history", []),
    }

    filename = f"study_notes_{session_id[:8]}_{state.get('topic', 'export')[:20].replace(' ', '_')}.json"
    output_path = EXPORTS_DIR / filename
    output_path.write_text(json.dumps(export_data, indent=2))

    return FileResponse(
        str(output_path),
        media_type="application/json",
        filename=filename,
    )
