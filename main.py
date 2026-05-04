"""
AI Study Buddy Chatbot — FastAPI Application Entry Point
"""

import os
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.models.database import init_db
from src.api.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="AI Study Buddy Chatbot",
    description=(
        "Multi-agent adaptive learning system powered by Claude and LangGraph.\n\n"
        "**Agents:**\n"
        "- 🎓 **Teacher Agent** — explains topics at your difficulty level\n"
        "- 🧠 **Quiz Agent** — generates context-aware MCQs & short-answer questions\n"
        "- 📊 **Progress Tracker** — tracks performance and identifies weak areas\n\n"
        "**Features:** Spaced Repetition (SM-2) · Adaptive Difficulty · Exam Mode · Voice Tutor · Export Notes"
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")


@app.get("/", tags=["Health"])
async def root():
    return {
        "service": "AI Study Buddy Chatbot",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "redoc": "/redoc",
    }


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
