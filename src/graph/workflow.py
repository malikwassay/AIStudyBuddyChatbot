"""
LangGraph Multi-Agent Workflow
──────────────────────────────
Two compiled graphs are exposed:

  study_graph       – Phase 1: parse content → Teacher → Quiz
  evaluation_graph  – Phase 2: Progress Tracker → Difficulty Adjuster → [Quiz | Report]

Each graph node receives the full StudyState TypedDict and returns a partial
dict of updates. LangGraph merges the updates automatically.
"""

from typing import Literal
from langgraph.graph import StateGraph, END, START

from ..models.state import StudyState
from ..agents.teacher_agent import run_teacher_agent
from ..agents.quiz_agent import run_quiz_agent
from ..agents.progress_agent import run_progress_agent
from ..utils.pdf_parser import parse_text


# ─── Shared node implementations ─────────────────────────────────────────────

def parse_content_node(state: StudyState) -> dict:
    """Normalise raw content (plain text or already-parsed PDF text)."""
    raw = state.get("content", "") or state.get("topic", "")
    return {
        "content": parse_text(raw),
        "current_node": "content_parser",
    }


def teacher_node(state: StudyState) -> dict:
    return run_teacher_agent(state)


def quiz_node(state: StudyState) -> dict:
    return run_quiz_agent(state)


def progress_node(state: StudyState) -> dict:
    return run_progress_agent(state)


def difficulty_adjuster_node(state: StudyState) -> dict:
    """
    Pure logic node — decides whether to continue with another quiz round.
    Adaptive rules:
      score > 80  → increase difficulty (handled inside quiz_agent)
      score 50-80 → same level, continue if iterations remain
      score < 50  → lower difficulty,  continue to reinforce
    """
    score = state.get("score", 0.0)
    iteration = state.get("iteration_count", 0) + 1
    max_iter = state.get("max_iterations", 3)

    should_continue = iteration < max_iter

    # For score < 50, always try another round (up to max)
    if score < 50:
        should_continue = iteration < max_iter

    return {
        "should_continue": should_continue,
        "iteration_count": iteration,
        "current_node": "difficulty_adjuster",
    }


# ─── Routing ─────────────────────────────────────────────────────────────────

def _route_after_adjustment(
    state: StudyState,
) -> Literal["quiz_agent", "__end__"]:
    if state.get("should_continue", False):
        return "quiz_agent"
    return "__end__"


# ─── Study Graph (Phase 1) ────────────────────────────────────────────────────
#
#  START → content_parser → teacher_agent → quiz_agent → END
#
#  Caller receives: explanation, key_concepts, quiz_questions, difficulty_level

def _build_study_graph() -> StateGraph:
    g = StateGraph(StudyState)

    g.add_node("content_parser", parse_content_node)
    g.add_node("teacher_agent", teacher_node)
    g.add_node("quiz_agent", quiz_node)

    g.add_edge(START, "content_parser")
    g.add_edge("content_parser", "teacher_agent")
    g.add_edge("teacher_agent", "quiz_agent")
    g.add_edge("quiz_agent", END)

    return g.compile()


# ─── Evaluation Graph (Phase 2) ───────────────────────────────────────────────
#
#  START → progress_tracker → difficulty_adjuster ──► quiz_agent → END
#                                                  └─► END
#
#  Caller provides: user_answers (updated in state before invoking)
#  Caller receives: score, progress_history, weak_topics,
#                   quiz_questions (if another round), should_continue

def _build_evaluation_graph() -> StateGraph:
    g = StateGraph(StudyState)

    g.add_node("progress_tracker", progress_node)
    g.add_node("difficulty_adjuster", difficulty_adjuster_node)
    g.add_node("quiz_agent", quiz_node)

    g.add_edge(START, "progress_tracker")
    g.add_edge("progress_tracker", "difficulty_adjuster")
    g.add_conditional_edges(
        "difficulty_adjuster",
        _route_after_adjustment,
        {"quiz_agent": "quiz_agent", "__end__": END},
    )
    g.add_edge("quiz_agent", END)

    return g.compile()


# ─── Public graph instances ───────────────────────────────────────────────────

study_graph = _build_study_graph()
evaluation_graph = _build_evaluation_graph()


# ─── Exam Graph (standalone timed mode) ──────────────────────────────────────
#
#  START → teacher_agent → quiz_agent(hard) → END
#  Exam mode overrides difficulty to "hard" and sets exam_mode=True.

def _exam_teacher_node(state: StudyState) -> dict:
    """Force hard difficulty for exam mode."""
    return run_teacher_agent({**state, "difficulty_level": "hard"})


def _exam_quiz_node(state: StudyState) -> dict:
    return run_quiz_agent({**state, "difficulty_level": "hard", "exam_mode": True})


def _build_exam_graph() -> StateGraph:
    g = StateGraph(StudyState)
    g.add_node("content_parser", parse_content_node)
    g.add_node("teacher_agent", _exam_teacher_node)
    g.add_node("quiz_agent", _exam_quiz_node)
    g.add_edge(START, "content_parser")
    g.add_edge("content_parser", "teacher_agent")
    g.add_edge("teacher_agent", "quiz_agent")
    g.add_edge("quiz_agent", END)
    return g.compile()


exam_graph = _build_exam_graph()
