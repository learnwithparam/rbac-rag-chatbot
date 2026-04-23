"""
LLM Provider
============

Lightweight, sync provider abstraction for OpenRouter.

Why a provider pattern when we only use one backend?

OpenRouter is OpenAI-compatible, so the OpenAI SDK works verbatim once you
swap the `base_url`. Wrapping it in a small class gives us one obvious place
to swap models, add retries, or route to a different backend later, without
editing rag_chat.py every time.

The other workshops in the bootcamp use a larger async multi-provider version
of this module. This is the sync, single-provider cut appropriate for a
Gradio app.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import List, Optional

from openai import OpenAI


class LLMProvider(ABC):
    """Minimal contract every provider must satisfy."""

    @abstractmethod
    def chat(
        self,
        messages: List[dict],
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> str:
        ...


class OpenRouterProvider(LLMProvider):
    """Chat completions via OpenRouter using the OpenAI SDK.

    OpenRouter exposes an OpenAI-compatible API at
    https://openrouter.ai/api/v1, so we point the OpenAI SDK at it and
    everything else is identical.
    """

    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
            default_headers={
                "HTTP-Referer": os.getenv("OPENROUTER_HTTP_REFERER", ""),
                "X-Title": os.getenv("OPENROUTER_APP_NAME", "rbac-rag-chatbot"),
            },
            max_retries=2,
            timeout=60.0,
        )

    def chat(
        self,
        messages: List[dict],
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""


def get_llm_provider(model: Optional[str] = None) -> LLMProvider:
    """Factory: read env, return a configured provider.

    The workshop ships with OpenRouter only. If you extend the course to
    support OpenAI, Fireworks, or Gemini, add a branch here and a matching
    class above. That is the only line rag_chat.py needs to stay ignorant of.
    """
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key."
        )

    chosen_model = model or os.getenv("OPENROUTER_MODEL", "minimax/minimax-m2:free")
    return OpenRouterProvider(api_key=api_key, model=chosen_model)
