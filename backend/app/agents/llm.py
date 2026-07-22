"""Shared CrewAI LLM factory. One config constant, not hardcoded per-call
(see docs/PLAN.md decision #1 — flip MODEL_NAME to swap GPT tiers)."""

from crewai import LLM

from app.config import settings


def get_llm() -> LLM:
    return LLM(model=f"openai/{settings.model_name}")
