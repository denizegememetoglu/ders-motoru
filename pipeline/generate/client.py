"""Small, dependency-free client for a JSON-capable, OpenAI-compatible LLM API.

The provider is deliberately configured entirely through environment variables.
That keeps API secrets out of course files, the image, and the SQLite store.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class GenerationError(RuntimeError):
    """An LLM request or its structured response could not be used."""


class BudgetExceeded(GenerationError):
    """Raised before a request that would exceed the declared hard budget."""


@dataclass(frozen=True)
class LLMResult:
    payload: Any
    input_tokens: int | None = None
    output_tokens: int | None = None


class ContentCache:
    """Content-addressed, local cache for every token-spending stage."""

    def __init__(self, course_dir: Path) -> None:
        self.root = course_dir / ".ders-cache"
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(*parts: Any) -> str:
        canonical = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return sha256(canonical.encode("utf-8")).hexdigest()

    def get(self, stage: str, key: str) -> Any | None:
        path = self.root / stage / f"{key}.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def put(self, stage: str, key: str, value: Any) -> Path:
        directory = self.root / stage
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{key}.json"
        # A one-file atomic replacement avoids partial cache entries after an
        # interrupted build without needing a database for disposable artifacts.
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
        return path


class TokenBudget:
    """Conservative accounting that cannot make an over-budget API request.

    API tokenizers differ, so a request is charged by its UTF-8 character count
    plus its requested output ceiling.  It overestimates rather than making the
    advertised ``--budget-tokens`` ceiling advisory.
    """

    def __init__(self, limit: int | None) -> None:
        if limit is not None and limit < 0:
            raise ValueError("token budget must be non-negative")
        self.limit = limit
        self.used = 0
        self.skipped: list[str] = []

    @staticmethod
    def estimate(request_body: dict[str, Any], max_output_tokens: int) -> int:
        wire = json.dumps(request_body, ensure_ascii=False, separators=(",", ":"))
        return len(wire.encode("utf-8")) + max(0, max_output_tokens)

    def charge_or_skip(self, estimate: int, label: str) -> bool:
        if self.limit is not None and self.used + estimate > self.limit:
            self.skipped.append(label)
            return False
        self.used += estimate
        return True

    def report(self) -> dict[str, Any]:
        return {"limit": self.limit, "charged": self.used, "skipped": self.skipped}


def _json_from_text(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise GenerationError(f"model did not return valid JSON: {exc.msg}") from exc


class OpenAICompatibleClient:
    """Build-time JSON client, with an intentionally stable prompt prefix.

    Keeping ``system_prompt`` byte-for-byte stable makes provider-side prompt
    caching effective where it is available; ``ContentCache`` avoids repeated
    calls altogether for identical source/prompt/model/parameter inputs.
    """

    def __init__(self, *, base_url: str, api_key: str, models: dict[str, str], timeout: int = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.models = models
        self.timeout = timeout

    @classmethod
    def from_environment(cls) -> "OpenAICompatibleClient | None":
        key = os.environ.get("DERS_LLM_API_KEY")
        url = os.environ.get("DERS_LLM_BASE_URL")
        if not key or not url:
            return None
        models = {
            "cheap": os.environ.get("DERS_MODEL_CHEAP", "cheap"),
            "balanced": os.environ.get("DERS_MODEL_BALANCED", "balanced"),
            "max": os.environ.get("DERS_MODEL_MAX", "max"),
        }
        return cls(base_url=url, api_key=key, models=models)

    def make_request(
        self,
        *,
        tier: str,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        if tier not in self.models:
            raise GenerationError(f"unknown model tier: {tier}")
        return {
            "model": self.models[tier],
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_output_tokens,
            # Providers that do not support this may reject it; that is handled
            # below by a JSON-only retry without weakening parsing guarantees.
            "response_format": {"type": "json_object"},
        }

    @staticmethod
    def with_feedback(body: dict[str, Any], previous: Any, error: str) -> dict[str, Any]:
        """Extend the conversation with the rejected attempt and the reason.

        The original messages stay untouched at the front, so the byte-stable
        prompt prefix — and any provider-side prompt cache — survives retries.
        """
        shown = json.dumps(previous, ensure_ascii=False)[:2000]
        messages = list(body["messages"]) + [
            {"role": "assistant", "content": shown},
            {"role": "user", "content":
                f"Bu çıktı reddedildi: {error}\n"
                "Aynı görevi tekrar yap ve SADECE düzeltilmiş JSON nesnesini döndür."},
        ]
        return {**body, "messages": messages}

    def call_json(self, body: dict[str, Any]) -> LLMResult:
        def request(payload: dict[str, Any]) -> dict[str, Any]:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = Request(
                f"{self.base_url}/chat/completions",
                data=raw,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                method="POST",
            )
            try:
                with urlopen(req, timeout=self.timeout) as response:  # nosec B310 - configured by the user
                    return json.loads(response.read().decode("utf-8"))
            except HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                raise GenerationError(f"LLM HTTP {exc.code}: {detail}") from exc
            except (URLError, TimeoutError, OSError) as exc:
                raise GenerationError(f"LLM request failed: {exc}") from exc
            except json.JSONDecodeError as exc:
                raise GenerationError("LLM response was not JSON") from exc

        try:
            response = request(body)
        except GenerationError as exc:
            # A compatibility fallback for APIs which accept chat completions but
            # not OpenAI's response_format object.  The prompt still demands JSON.
            if "response_format" not in str(exc):
                raise
            fallback = dict(body)
            fallback.pop("response_format", None)
            response = request(fallback)
        choices = response.get("choices") or []
        if not choices:
            raise GenerationError("LLM response contains no choices")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            raise GenerationError("LLM response contains no text content")
        usage = response.get("usage") or {}
        return LLMResult(
            payload=_json_from_text(content),
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
        )
