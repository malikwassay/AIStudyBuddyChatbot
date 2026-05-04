"""
SM-2 Spaced Repetition Engine.

References the classic SuperMemo 2 algorithm:
https://www.supermemo.com/en/archives1990-2015/english/ol/sm2

Quality scale used here (mapped from quiz score %):
  5 – perfect response                   (score >= 90)
  4 – correct after hesitation           (score >= 75)
  3 – correct with difficulty            (score >= 60)
  2 – incorrect; easy to remember        (score >= 40)
  1 – incorrect; difficult               (score >= 20)
  0 – blackout                           (score <  20)
"""

from datetime import date, timedelta
from typing import Dict, Any, Optional
from ..models.database import (
    upsert_topic_progress,
    get_topic_progress,
    get_due_reviews,
    get_all_progress,
)
from ..models.state import SpacedRepetitionItem


def _score_to_quality(score_pct: float) -> int:
    if score_pct >= 90:
        return 5
    if score_pct >= 75:
        return 4
    if score_pct >= 60:
        return 3
    if score_pct >= 40:
        return 2
    if score_pct >= 20:
        return 1
    return 0


def _sm2_update(
    easiness_factor: float,
    interval: int,
    repetitions: int,
    quality: int,
) -> tuple[float, int, int]:
    """
    Returns (new_easiness_factor, new_interval, new_repetitions).
    """
    if quality < 3:
        # Failed – restart the interval sequence
        repetitions = 0
        interval = 1
    else:
        if repetitions == 0:
            interval = 1
        elif repetitions == 1:
            interval = 6
        else:
            interval = round(interval * easiness_factor)
        repetitions += 1

    # Update EF (clamped to minimum 1.3)
    ef = easiness_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    ef = max(1.3, ef)

    return ef, interval, repetitions


class SpacedRepetitionEngine:
    """
    Manages the SM-2 spaced repetition schedule for study topics.
    Backed by SQLite via database.py.
    """

    def record_session(
        self,
        topic: str,
        score_pct: float,
        total_questions: int,
        correct_count: int,
    ) -> SpacedRepetitionItem:
        """
        Update the SM-2 schedule for a topic after a study session.
        Returns the updated SpacedRepetitionItem.
        """
        existing = get_topic_progress(topic)
        if existing:
            ef = existing["easiness_factor"]
            interval = existing["interval_days"]
            repetitions = existing["repetitions"]
        else:
            ef, interval, repetitions = 2.5, 1, 0

        quality = _score_to_quality(score_pct)
        ef, interval, repetitions = _sm2_update(ef, interval, repetitions, quality)

        next_review = (date.today() + timedelta(days=interval)).isoformat()

        upsert_topic_progress(
            topic=topic,
            easiness_factor=ef,
            interval_days=interval,
            repetitions=repetitions,
            next_review=next_review,
            last_score=score_pct,
            correct_delta=correct_count,
            attempt_delta=total_questions,
        )

        return SpacedRepetitionItem(
            topic=topic,
            easiness_factor=ef,
            interval=interval,
            repetitions=repetitions,
            next_review=next_review,
            last_score=score_pct,
        )

    def get_due_topics(self) -> list[Dict[str, Any]]:
        """Return topics due for review today."""
        return get_due_reviews()

    def get_schedule(self) -> list[Dict[str, Any]]:
        """Return the full schedule for all tracked topics."""
        return get_all_progress()

    def get_topic_info(self, topic: str) -> Optional[Dict[str, Any]]:
        return get_topic_progress(topic)

    def days_until_review(self, topic: str) -> Optional[int]:
        info = get_topic_progress(topic)
        if not info:
            return None
        delta = date.fromisoformat(info["next_review"]) - date.today()
        return max(0, delta.days)
