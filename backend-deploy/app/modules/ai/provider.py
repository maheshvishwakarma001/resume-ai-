from dataclasses import dataclass
import logging
import time
from typing import Protocol
import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AIResponse:
    """Structured response from an AI provider adapter."""

    provider: str
    model: str
    content: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


class AIProviderAdapter(Protocol):
    """Protocol for backend AI provider adapters."""

    def generate(self, system_prompt: str, user_prompt: str) -> AIResponse:
        ...


class UnconfiguredAIAdapter:
    """Fallback adapter when AI_MODEL_PROVIDER or AI_MODEL_API_KEY is not configured."""

    def generate(self, system_prompt: str, user_prompt: str) -> AIResponse:
        raise RuntimeError(
            "AI provider is not configured. Set AI_MODEL_PROVIDER, AI_MODEL_API_KEY, and AI_MODEL_NAME in backend/.env."
        )


class LocalRuleBasedAdapter:
    """Deterministic local assistant for development when no external LLM key is supplied."""

    def __init__(self, model: str = "rentsafe-deterministic-v1") -> None:
        self.provider = "local"
        self.model = model

    def generate(self, system_prompt: str, user_prompt: str) -> AIResponse:
        text = user_prompt.strip()
        lower = text.lower()
        sys_lower = system_prompt.lower()

        if "maintenance" in sys_lower:
            category = "other"
            for cat, kws in [
                ("plumbing", ("leak", "pipe", "sink", "tap", "water", "drain")),
                ("electrical", ("power", "switch", "wiring", "light", "fan", "short")),
                ("appliances", ("ac", "fridge", "geyser", "washing", "microwave")),
                ("carpentry", ("door", "lock", "hinge", "wardrobe", "window")),
                ("painting", ("paint", "wall", "damp", "crack")),
            ]:
                if any(k in lower for k in kws):
                    category = cat
                    break
            priority = (
                "urgent"
                if any(k in lower for k in ("urgent", "spark", "flood", "burst", "no power"))
                else "high"
                if any(k in lower for k in ("leak", "broken", "not working"))
                else "medium"
            )
            content = (
                f"[Local Deterministic Analysis]\n"
                f"• Suggested Category: {category}\n"
                f"• Suggested Priority: {priority}\n"
                f"• Recommended Next Step: Assign a verified {category} vendor and notify the tenant.\n"
                f"• Summary: {text[:240]}"
            )
        elif "agreement" in sys_lower:
            checks = [
                ("Rent & Due Date", any(k in lower for k in ("rent", "inr", "₹", "rs"))),
                ("Security Deposit", "deposit" in lower),
                ("Notice Period", "notice" in lower),
                ("Lock-in / Term", any(k in lower for k in ("month", "term", "lock"))),
            ]
            lines = [
                f"• {name}: {'Present' if ok else 'Not mentioned — verify before approval'}"
                for name, ok in checks
            ]
            content = (
                "[Local Deterministic Agreement Review]\n"
                + "\n".join(lines)
                + "\n• Compliance Note: Verify state-specific registration/stamp duty rules (e.g., Maharashtra Leave & License, Karnataka Rent Act)."
            )
        elif "settlement" in sys_lower:
            content = (
                "[Local Deterministic Settlement Assistant]\n"
                "• All deposit deductions must be backed by itemized move-out inspection evidence.\n"
                "• Routine wear and tear is excluded from deductions.\n"
                "• Final refundable amount is computed deterministically in integer paise by the backend."
            )
        else:
            content = (
                "[Local Deterministic Assistant]\n"
                f"• Request received ({len(text)} chars).\n"
                "• Status: Processed locally without external LLM API.\n"
                "• To enable generative LLM responses, set AI_MODEL_PROVIDER (gemini/openai/openrouter/anthropic) and AI_MODEL_API_KEY in backend/.env."
            )

        return AIResponse(
            provider=self.provider,
            model=self.model,
            content=content,
            prompt_tokens=max(1, len(text.split())),
            completion_tokens=max(1, len(content.split())),
        )


def _post_with_retry(url: str, headers: dict[str, str], payload: dict) -> dict:
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=30.0) as client:
                response = client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                return response.json()
        except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
            last_exc = exc
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                raise
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


class OpenAICompatibleAdapter:
    """Adapter for OpenAI and OpenAI-compatible endpoints (OpenRouter, etc.)."""

    def __init__(self, provider: str, api_key: str, model: str, base_url: str) -> None:
        self.provider = provider
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")

    def generate(self, system_prompt: str, user_prompt: str) -> AIResponse:
        data = _post_with_retry(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            payload={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
            },
        )
        usage = data.get("usage") or {}
        return AIResponse(
            provider=self.provider,
            model=self.model,
            content=data["choices"][0]["message"]["content"],
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )


class GeminiAdapter:
    """Adapter for Google Gemini Generative Language API."""

    def __init__(self, api_key: str, model: str, base_url: str) -> None:
        self.provider = "gemini"
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")

    def generate(self, system_prompt: str, user_prompt: str) -> AIResponse:
        url = f"{self.base_url}/models/{self.model}:generateContent?key={self.api_key}"
        data = _post_with_retry(
            url,
            headers={"Content-Type": "application/json"},
            payload={
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.2},
            },
        )
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        usage = data.get("usageMetadata") or {}
        return AIResponse(
            provider=self.provider,
            model=self.model,
            content=text,
            prompt_tokens=int(usage.get("promptTokenCount", 0)),
            completion_tokens=int(usage.get("candidatesTokenCount", 0)),
        )


class AnthropicAdapter:
    """Adapter for Anthropic Messages API."""

    def __init__(self, api_key: str, model: str, base_url: str) -> None:
        self.provider = "anthropic"
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")

    def generate(self, system_prompt: str, user_prompt: str) -> AIResponse:
        data = _post_with_retry(
            f"{self.base_url}/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            payload={
                "model": self.model,
                "max_tokens": 1024,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            },
        )
        usage = data.get("usage") or {}
        return AIResponse(
            provider=self.provider,
            model=self.model,
            content=data["content"][0]["text"],
            prompt_tokens=int(usage.get("input_tokens", 0)),
            completion_tokens=int(usage.get("output_tokens", 0)),
        )


def get_ai_provider_adapter() -> AIProviderAdapter:
    """Return the configured AI provider adapter without assuming a default provider."""
    settings = get_settings()
    provider = settings.AI_MODEL_PROVIDER.strip().lower()
    api_key = settings.AI_MODEL_API_KEY.strip()
    model = settings.AI_MODEL_NAME.strip()

    if provider == "local":
        return LocalRuleBasedAdapter(model=model or "rentsafe-deterministic-v1")

    if not provider or not api_key or api_key == "YOUR_EXISTING_ROTATED_KEY":
        return UnconfiguredAIAdapter()

    if provider in {"openai", "openrouter", "openai_compatible"}:
        default_base = (
            "https://openrouter.ai/api/v1"
            if provider == "openrouter"
            else "https://api.openai.com/v1"
        )
        return OpenAICompatibleAdapter(
            provider=provider,
            api_key=api_key,
            model=model or "gpt-4o-mini",
            base_url=settings.AI_MODEL_BASE_URL or default_base,
        )

    if provider in {"gemini", "google"}:
        return GeminiAdapter(
            api_key=api_key,
            model=model or "gemini-2.0-flash",
            base_url=settings.AI_MODEL_BASE_URL or "https://generativelanguage.googleapis.com/v1beta",
        )

    if provider == "anthropic":
        return AnthropicAdapter(
            api_key=api_key,
            model=model or "claude-3-5-sonnet-latest",
            base_url=settings.AI_MODEL_BASE_URL or "https://api.anthropic.com",
        )

    logger.warning("Unsupported AI_MODEL_PROVIDER configured: %s", provider)
    return UnconfiguredAIAdapter()
