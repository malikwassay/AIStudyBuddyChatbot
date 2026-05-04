import json
import os
from datetime import datetime
from typing import List, Dict
import anthropic
from ..models.state import StudyState, ProgressEntry

_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
_MODEL = os.getenv("MODEL_NAME", "claude-sonnet-4-6")

_SYSTEM_PROMPT = """\
You are a learning analytics specialist for an adaptive education system.

Given a student's quiz results, you will:
1. Identify which topics and concepts the student is weak on
2. Detect improvement or regression trends
3. Produce actionable recommendations

Always respond with a single valid JSON object.

Schema:
{
  "weak_topics": ["<topic 1>", ...],
  "strength_topics": ["<topic 1>", ...],
  "trend": "improving | stable | declining",
  "recommendations": ["<rec 1>", "<rec 2>", ...],
  "insight": "<one-sentence overall insight>"
}
"""


def _score_answers(
    questions: List[Dict],
    answers: List[str],
) -> tuple[float, List[Dict]]:
    """
    Returns (percentage_score, list_of_result_dicts).
    Flexible matching: case-insensitive, strips whitespace.
    For MCQs, also matches the leading letter (A, B, C, D).
    """
    if not questions:
        return 0.0, []

    results = []
    correct = 0

    for i, q in enumerate(questions):
        user_ans = answers[i].strip().lower() if i < len(answers) else ""
        correct_ans = q.get("correct_answer", "").strip().lower()

        is_correct = user_ans == correct_ans

        # MCQ leniency: accept just the letter
        if not is_correct and q.get("type") == "mcq" and correct_ans:
            correct_letter = correct_ans[0]  # e.g. "a" from "a) photosynthesis"
            is_correct = user_ans == correct_letter or user_ans.startswith(correct_letter + ")")

        if is_correct:
            correct += 1

        results.append({
            "question_id": q.get("id", ""),
            "question": q.get("question", ""),
            "user_answer": answers[i] if i < len(answers) else "",
            "correct_answer": q.get("correct_answer", ""),
            "is_correct": is_correct,
            "topic": q.get("topic", ""),
            "difficulty": q.get("difficulty", ""),
            "explanation": q.get("explanation", ""),
        })

    score = round(100 * correct / len(questions), 1)
    return score, results


def run_progress_agent(state: StudyState) -> dict:
    """
    Node: Progress Tracker Agent
    Scores answers, updates history, identifies weak topics, calls Claude for insights.
    """
    questions: List[Dict] = state.get("quiz_questions", [])
    answers: List[str] = state.get("user_answers", [])
    topic = state.get("topic", "")
    difficulty = state.get("difficulty_level", "easy")
    session_id = state.get("session_id", "")
    history: List[ProgressEntry] = state.get("progress_history", [])
    accuracy_trend: List[float] = state.get("accuracy_trend", [])

    score, results = _score_answers(questions, answers)
    correct_count = sum(1 for r in results if r["is_correct"])

    # Build progress entry
    now = datetime.utcnow().isoformat()
    entry: ProgressEntry = {
        "session_id": session_id,
        "timestamp": now,
        "score": score,
        "difficulty_level": difficulty,
        "total_questions": len(questions),
        "correct_answers": correct_count,
        "topic": topic,
        "weak_areas": [r["topic"] for r in results if not r["is_correct"]],
    }
    updated_history = history + [entry]
    updated_trend = accuracy_trend + [score]

    # Gather wrong topics for Claude analysis
    wrong_topics = list({r["topic"] for r in results if not r["is_correct"]})
    right_topics = list({r["topic"] for r in results if r["is_correct"]})
    prev_scores = accuracy_trend[-5:] if accuracy_trend else []

    user_message = (
        f"Topic: {topic}\n"
        f"Current score: {score}%\n"
        f"Previous scores (last 5): {prev_scores}\n"
        f"Incorrect sub-topics: {wrong_topics}\n"
        f"Correct sub-topics: {right_topics}\n\n"
        "Analyse this and produce the JSON report."
    )

    response = _client.messages.create(
        model=_MODEL,
        max_tokens=1024,
        system=[
            {
                "type": "text",
                "text": _SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[{"role": "user", "content": user_message}],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0]

    analysis = json.loads(raw)

    return {
        "score": score,
        "progress_history": updated_history,
        "accuracy_trend": updated_trend,
        "weak_topics": analysis.get("weak_topics", wrong_topics),
        "current_node": "progress_agent",
        "error": None,
        # Pass structured results so routes can log them to DB
        "_quiz_results": results,
        "_analysis": analysis,
    }
