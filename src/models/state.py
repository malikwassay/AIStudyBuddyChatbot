from typing import TypedDict, Optional, List, Dict, Any


class QuizQuestion(TypedDict):
    id: str
    question: str
    type: str                    # "mcq" | "short_answer"
    options: Optional[List[str]] # For MCQ only
    correct_answer: str
    explanation: str
    topic: str
    difficulty: str


class ProgressEntry(TypedDict):
    session_id: str
    timestamp: str
    score: float
    difficulty_level: str
    total_questions: int
    correct_answers: int
    topic: str
    weak_areas: List[str]


class SpacedRepetitionItem(TypedDict):
    topic: str
    easiness_factor: float  # SM-2: starts at 2.5
    interval: int           # Days until next review
    repetitions: int
    next_review: str        # ISO date string
    last_score: float


class StudyState(TypedDict):
    # Session identity
    session_id: str
    topic: str

    # Content pipeline
    content: str            # Raw text from PDF or user input
    explanation: str        # Teacher agent output
    key_concepts: List[str]

    # Quiz data
    quiz_questions: List[QuizQuestion]
    user_answers: List[str]

    # Performance tracking
    score: float
    difficulty_level: str   # "easy" | "medium" | "hard"

    # History & analytics
    progress_history: List[ProgressEntry]
    weak_topics: List[str]
    accuracy_trend: List[float]

    # Spaced repetition
    spaced_repetition_schedule: Dict[str, SpacedRepetitionItem]

    # Exam mode config
    exam_mode: bool
    exam_time_limit: int    # Seconds; 0 = no limit

    # Graph control
    should_continue: bool
    iteration_count: int
    max_iterations: int

    # Diagnostics
    error: Optional[str]
    current_node: str
