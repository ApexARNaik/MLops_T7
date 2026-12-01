"""Exa web research adapter with explicit citation metadata."""
from __future__ import annotations

import requests

from backend.config.integrations import settings
from backend.providers.groq import ProviderNotConfigured


def search(query: str, *, num_results: int = 5) -> list[dict[str, str]]:
    if not settings.exa_api_key:
        raise ProviderNotConfigured("Exa is not configured. Set EXA_API_KEY on the backend.")
    response = requests.post(
        settings.exa_api_url,
        headers={"x-api-key": settings.exa_api_key, "Content-Type": "application/json"},
        json={"query": query, "type": "auto", "numResults": num_results, "contents": {"text": {"maxCharacters": 6000}}},
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    results = []
    for item in payload.get("results", []):
        url = item.get("url")
        title = item.get("title") or url
        if url:
            results.append({"title": str(title), "url": str(url), "text": str(item.get("text") or "")})
    return results
