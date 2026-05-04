import json
import os
import anthropic
from ..models.state import StudyState

_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
_MODEL = os.getenv("MODEL_NAME", "claude-sonnet-4-6")

_SYSTEM_PROMPT = """\
You are an expert teacher and adaptive educator.

Your responsibilities:
- Explain topics clearly at the requested difficulty level
- Break complex ideas into digestible key concepts
- Provide concrete, relatable examples
- Match vocabulary and depth to the learner's level:
  * easy   → use analogies, everyday language, avoid jargon
  * medium → introduce proper terminology, moderate depth
  * hard   → full technical depth, formal definitions

Always respond with a single valid JSON object — no markdown, no prose outside JSON.

Schema:
{
  "explanation": "<multi-paragraph explanation>",
  "key_concepts": ["<concept 1>", "<concept 2>", ...],
  "examples": ["<example 1>", "<example 2>", ...],
  "summary": "<one-paragraph recap>"
}
"""


def run_teacher_agent(state: StudyState) -> dict:
    """
    Node: Teacher Agent
    Converts raw content into a structured, difficulty-adapted explanation.
    """
    topic = state.get("topic", "")
    content = state.get("content", "")
    difficulty = state.get("difficulty_level", "easy")
    weak_topics = state.get("weak_topics", [])

    # Focus the explanation on weak areas when available
    weak_context = ""
    if weak_topics:
        weak_context = (
            f"\nPay extra attention to these weak areas the student has shown: "
            f"{', '.join(weak_topics[:5])}"
        )

    user_message = (
        f"Topic: {topic}\n"
        f"Difficulty level: {difficulty}\n"
        f"{weak_context}\n\n"
        f"Content to explain:\n{content[:6000] if content else '(no additional content — use your knowledge)'}\n\n"
        "Produce the JSON explanation now."
    )

    response = _client.messages.create(
        model=_MODEL,
        max_tokens=2048,
        system=[
            {
                "type": "text",
                "text": _SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},  # Cache stable system prompt
            }
        ],
        messages=[{"role": "user", "content": user_message}],
    )

    raw = response.content[0].text.strip()
    # Strip accidental markdown fences
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0]

    result = json.loads(raw)

    return {
        "explanation": result.get("explanation", ""),
        "key_concepts": result.get("key_concepts", []),
        "current_node": "teacher_agent",
        "error": None,
    }
