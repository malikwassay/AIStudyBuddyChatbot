import json
import os
import uuid
import anthropic
from ..models.state import StudyState

_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
_MODEL = os.getenv("MODEL_NAME", "claude-sonnet-4-6")

_SYSTEM_PROMPT = """\
You are an expert quiz designer for adaptive learning systems.

Your responsibilities:
- Generate high-quality, context-grounded questions strictly from the provided explanation
- Never invent questions unrelated to the given content
- Vary question types based on the difficulty level:
  * easy   → 4 MCQs, 1 short answer  (simple recall and recognition)
  * medium → 3 MCQs, 2 short answers (comprehension and application)
  * hard   → 2 MCQs, 3 short answers (analysis, synthesis, evaluation)
- MCQ options must include 1 correct answer and 3 plausible distractors
- Short answers must have a concise, unambiguous correct answer (max 10 words)
- Explanation field must clarify WHY the correct answer is right

Always respond with a single valid JSON object — no markdown outside JSON.

Schema:
{
  "questions": [
    {
      "id": "<uuid-string>",
      "question": "<question text>",
      "type": "mcq",
      "options": ["A) ...", "B) ...", "C) ...", "D) ..."],
      "correct_answer": "A) ...",
      "explanation": "<why this is correct>",
      "topic": "<sub-topic this tests>",
      "difficulty": "<easy|medium|hard>"
    },
    {
      "id": "<uuid-string>",
      "question": "<question text>",
      "type": "short_answer",
      "options": null,
      "correct_answer": "<brief answer>",
      "explanation": "<why this is correct>",
      "topic": "<sub-topic>",
      "difficulty": "<easy|medium|hard>"
    }
  ]
}
"""


def _pre_assign_ids(questions: list) -> list:
    for q in questions:
        if not q.get("id"):
            q["id"] = str(uuid.uuid4())
    return questions


def run_quiz_agent(state: StudyState) -> dict:
    """
    Node: Quiz Agent
    Generates context-aware, difficulty-adapted quiz questions.
    Adaptive logic:
      score > 80% → increase difficulty
      score 50-80% → keep same level
      score < 50%  → lower difficulty
    """
    explanation = state.get("explanation", "")
    key_concepts = state.get("key_concepts", [])
    difficulty = state.get("difficulty_level", "easy")
    topic = state.get("topic", "")
    score = state.get("score", -1.0)  # -1 means first round

    # Adaptive difficulty adjustment based on previous score
    if score >= 0:
        if score > 80:
            difficulty = {"easy": "medium", "medium": "hard", "hard": "hard"}[difficulty]
        elif score < 50:
            difficulty = {"easy": "easy", "medium": "easy", "hard": "medium"}[difficulty]
        # 50-80 → keep same level

    user_message = (
        f"Topic: {topic}\n"
        f"Difficulty: {difficulty}\n"
        f"Key concepts to test: {', '.join(key_concepts[:10])}\n\n"
        f"Explanation to base questions on:\n{explanation[:5000]}\n\n"
        "Generate the quiz JSON now."
    )

    response = _client.messages.create(
        model=_MODEL,
        max_tokens=2048,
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

    result = json.loads(raw)
    questions = _pre_assign_ids(result.get("questions", []))

    return {
        "quiz_questions": questions,
        "difficulty_level": difficulty,
        "user_answers": [],    # Reset answers for new quiz round
        "current_node": "quiz_agent",
        "error": None,
    }
