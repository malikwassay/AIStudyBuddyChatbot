"""
Voice Tutor — converts text explanations to audio using gTTS.

gTTS requires an internet connection (calls Google's TTS service).
Generated MP3 files are saved to AUDIO_DIR and served via FastAPI.
"""

import os
import hashlib
from pathlib import Path
from typing import Optional

AUDIO_DIR = Path(os.getenv("AUDIO_DIR", "./audio_files"))
AUDIO_DIR.mkdir(parents=True, exist_ok=True)


def _text_hash(text: str, lang: str) -> str:
    return hashlib.sha256(f"{lang}:{text}".encode()).hexdigest()[:16]


def generate_voice_explanation(
    text: str,
    lang: str = "en",
    slow: bool = False,
) -> Optional[Path]:
    """
    Convert text to speech and save as MP3.
    Returns the Path to the audio file, or None on failure.

    Caches results by content hash to avoid re-generating identical audio.
    """
    try:
        from gtts import gTTS
    except ImportError as exc:
        raise ImportError("gTTS is required: pip install gTTS") from exc

    filename = f"{_text_hash(text, lang)}.mp3"
    output_path = AUDIO_DIR / filename

    if output_path.exists():
        return output_path

    # gTTS has a 5000-character limit per request; chunk if needed
    max_chunk = 4500
    chunks = [text[i : i + max_chunk] for i in range(0, len(text), max_chunk)]

    if len(chunks) == 1:
        tts = gTTS(text=text, lang=lang, slow=slow)
        tts.save(str(output_path))
    else:
        # Merge chunks by saving each to a temp file then concatenating bytes
        import tempfile
        audio_bytes = b""
        for chunk in chunks:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp_path = tmp.name
            gTTS(text=chunk, lang=lang, slow=slow).save(tmp_path)
            with open(tmp_path, "rb") as f:
                audio_bytes += f.read()
            os.unlink(tmp_path)
        output_path.write_bytes(audio_bytes)

    return output_path


def list_cached_audio() -> list[str]:
    """Return filenames of all cached audio files."""
    return [f.name for f in AUDIO_DIR.glob("*.mp3")]


def clear_audio_cache() -> int:
    """Delete all cached audio files. Returns count deleted."""
    deleted = 0
    for f in AUDIO_DIR.glob("*.mp3"):
        f.unlink()
        deleted += 1
    return deleted
