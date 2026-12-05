"""AI vision providers. All OpenAI-compatible APIs (OpenRouter, Ollama, OpenAI, ...) share one implementation."""

import base64
import json
import logging
import re
from typing import Protocol

import httpx
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.importer.prompt import REPAIR_PROMPT, SYSTEM_PROMPT, build_user_text
from app.importer.schema import PageResult

log = logging.getLogger(__name__)


class ProviderError(Exception):
    """A user-presentable failure for one page (no secrets in the message)."""


class VisionProvider(Protocol):
    def extract_page(
        self, image_jpeg: bytes, *, page_no: int, pages_total: int, previous: dict | None, text_hint: str
    ) -> PageResult: ...


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_page_json(content: str) -> PageResult:
    """Parse the model answer into a PageResult. Raises ValueError with a short reason."""
    text = _FENCE.sub("", content.strip()).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        if text.startswith("[") and text.endswith("]"):
            text = '{"recipes": ' + text + "}"
        else:
            raise ValueError("no JSON object found")
    else:
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid JSON ({e.msg} at position {e.pos})") from None
    if isinstance(data, dict) and "recipes" not in data and ("title" in data or "ingredients" in data):
        data = {"recipes": [data]}
    if not isinstance(data, dict):
        raise ValueError("top level is not an object")
    try:
        return PageResult.model_validate(data).cleaned()
    except ValidationError as e:
        raise ValueError(f"schema mismatch: {e.errors()[0].get('msg', 'invalid')}") from None


class OpenAICompatibleProvider:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.settings = settings
        self.client = client or httpx.Client(timeout=settings.ai_timeout_seconds)
        self._json_mode = True

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.settings.ai_api_key:
            headers["Authorization"] = f"Bearer {self.settings.ai_api_key.get_secret_value()}"
        if "openrouter.ai" in self.settings.ai_base_url:
            headers["HTTP-Referer"] = self.settings.public_base_url
            headers["X-Title"] = self.settings.app_name
        return headers

    def _chat(self, messages: list[dict]) -> str:
        body: dict = {
            "model": self.settings.ai_model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": self.settings.ai_max_tokens,
        }
        if self._json_mode:
            body["response_format"] = {"type": "json_object"}
        url = self.settings.ai_base_url.rstrip("/") + "/chat/completions"
        try:
            resp = self.client.post(url, headers=self._headers(), json=body)
        except httpx.TimeoutException:
            raise ProviderError("ai_timeout") from None
        except httpx.HTTPError as e:
            log.warning("AI request failed: %s", type(e).__name__)
            raise ProviderError("ai_unreachable") from None

        if resp.status_code == 400 and self._json_mode:
            # Some models do not support response_format: retry once without it.
            self._json_mode = False
            return self._chat(messages)
        if resp.status_code in (401, 403):
            raise ProviderError("ai_auth_failed")
        if resp.status_code == 429:
            raise ProviderError("ai_rate_limited")
        if resp.status_code >= 400:
            log.warning("AI request returned HTTP %s: %s", resp.status_code, resp.text[:300])
            raise ProviderError(f"ai_http_{resp.status_code}")
        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("ai_bad_response") from None
        if isinstance(content, list):  # some providers return content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return content or ""

    def extract_page(
        self, image_jpeg: bytes, *, page_no: int, pages_total: int, previous: dict | None, text_hint: str
    ) -> PageResult:
        b64 = base64.b64encode(image_jpeg).decode("ascii")
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": build_user_text(page_no, pages_total, previous, text_hint)},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            },
        ]
        content = self._chat(messages)
        try:
            return parse_page_json(content)
        except ValueError as first_error:
            log.info("AI answer for page %s not parseable (%s), asking for repair", page_no, first_error)
            messages += [
                {"role": "assistant", "content": content[:20_000]},
                {"role": "user", "content": REPAIR_PROMPT.format(error=first_error)},
            ]
            content = self._chat(messages)
            try:
                return parse_page_json(content)
            except ValueError:
                raise ProviderError("ai_invalid_json") from None


class MockProvider:
    """Deterministic provider for development and tests (AI_PROVIDER=mock)."""

    def extract_page(
        self, image_jpeg: bytes, *, page_no: int, pages_total: int, previous: dict | None, text_hint: str
    ) -> PageResult:
        return PageResult.model_validate(
            {
                "recipes": [
                    {
                        "title": f"Beispielrezept (Seite {page_no})",
                        "servings": "4 Portionen",
                        "prep_time_minutes": 15,
                        "cook_time_minutes": 30,
                        "tags": ["beispiel"],
                        "ingredients": [
                            {"quantity": "250", "unit": "g", "name": "Mehl"},
                            {"quantity": "2", "unit": "", "name": "Eier", "note": "Größe M"},
                            {"quantity": "1", "unit": "Prise", "name": "Salz"},
                        ],
                        "steps": [
                            {"text": "Alle Zutaten zu einem glatten Teig verrühren."},
                            {"text": "30 Minuten bei 180 °C backen."},
                        ],
                        "uncertain": ["Backzeit schwer lesbar: 30 oder 35 Minuten?"],
                    }
                ]
            }
        ).cleaned()


_provider_override: VisionProvider | None = None


def set_provider_override(provider: VisionProvider | None) -> None:
    """Used by tests to inject a fake provider."""
    global _provider_override
    _provider_override = provider


def get_provider() -> VisionProvider:
    if _provider_override is not None:
        return _provider_override
    settings = get_settings()
    if settings.ai_provider == "mock":
        return MockProvider()
    return OpenAICompatibleProvider(settings)
