"""Local Ollama HTTP client with strict JSON schema validation and zero paid fallbacks."""

from __future__ import annotations

import logging
from typing import TypeVar
import httpx
from pydantic import BaseModel

from app.config.settings import Settings, get_settings
from app.utils.json_utils import JSONExtractionError, parse_validated_model

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class OllamaUnavailableError(RuntimeError):
    """Raised when local Ollama is unreachable or the requested model is unavailable."""


class OllamaClient:
    """Async client for local Ollama inference (`http://localhost:11434`)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def is_available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(f"{self.settings.ollama_base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    async def list_models(self) -> list[str]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self.settings.ollama_base_url}/api/tags")
                resp.raise_for_status()
                payload = resp.json()
                return [m["name"] for m in payload.get("models", []) if "name" in m]
        except Exception:
            return []

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str,
        schema: type[T],
        model: str | None = None,
        temperature: float = 0.2,
        max_retries: int = 1,
    ) -> T:
        target_model = model or self.settings.ollama_question_model
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]

        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.settings.ollama_timeout_seconds) as client:
                    response = await client.post(
                        f"{self.settings.ollama_base_url}/api/chat",
                        json={
                            "model": target_model,
                            "messages": messages,
                            "stream": False,
                            "format": "json",
                            "keep_alive": self.settings.ollama_keep_alive,
                            "options": {"temperature": temperature},
                        },
                    )
                    if response.status_code == 404:
                        raise OllamaUnavailableError(
                            f"Model '{target_model}' not found in local Ollama. Run: ollama pull {target_model}"
                        )
                    response.raise_for_status()
                    content = response.json()["message"]["content"]
                    return parse_validated_model(content, schema)
            except OllamaUnavailableError:
                raise
            except (httpx.ConnectError, httpx.TimeoutException, httpx.HTTPError) as exc:
                raise OllamaUnavailableError(f"Local Ollama server unavailable: {exc}") from exc
            except JSONExtractionError as exc:
                last_error = exc
                logger.warning("Attempt %d JSON validation failed: %s", attempt + 1, exc)
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous JSON failed validation ({exc}). "
                            "Respond ONLY with a valid JSON object matching all required keys."
                        ),
                    }
                )

        raise JSONExtractionError(f"Ollama failed to produce valid {schema.__name__}: {last_error}")
