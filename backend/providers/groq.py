"""Groq chat adapter. It is intentionally lazy and easy to replace in tests."""
from __future__ import annotations

from backend.config.integrations import settings


class ProviderNotConfigured(RuntimeError):
    pass


class ProviderResponseError(RuntimeError):
    pass


def chat(messages: list[dict[str, str]], *, temperature: float = 0.2, max_tokens: int | None = None) -> str:
    if not settings.groq_api_key:
        raise ProviderNotConfigured("Groq is not configured. Set GROQ_API_KEY on the backend.")
    try:
        from groq import Groq
    except ImportError as exc:
        raise ProviderNotConfigured("The Groq SDK is not installed on the backend.") from exc

    client = Groq(api_key=settings.groq_api_key)
    try:
        completion = client.chat.completions.create(
            model=settings.groq_model,
            messages=messages,
            temperature=temperature,
            max_completion_tokens=max_tokens or settings.groq_max_completion_tokens,
        )
    except Exception as exc:
        raise ProviderResponseError("Groq failed to generate a response.") from exc

    try:
        content = completion.choices[0].message.content
    except (AttributeError, IndexError, TypeError) as exc:
        raise ProviderResponseError("Groq returned an invalid response.") from exc
    if not content or not content.strip():
        raise ProviderResponseError("Groq returned an empty response.")
    return content
