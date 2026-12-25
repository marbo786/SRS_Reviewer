import json
import time
import httpx
from typing import Optional
from .base import BaseLLMProvider, LLMResponse
from ..core.config import get_settings


class RateLimitError(RuntimeError):
    def __init__(self, message: str = "ai_rate_limited", retry_after: Optional[float] = None):
        super().__init__(message)
        self.retry_after = retry_after


class GroqProvider(BaseLLMProvider):
    BASE_URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self):
        self.settings = get_settings()
        self._model = self.settings.LLM_MODEL

    @property
    def provider_name(self) -> str:
        return "groq"

    @property
    def default_model(self) -> str:
        return self._model

    async def complete(self, system_prompt: str, user_prompt: str, model: Optional[str] = None, *, json_mode: Optional[bool] = None) -> LLMResponse:
        chosen_model = model or self._model
        headers = {
            "Authorization": f"Bearer {self.settings.GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": chosen_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.1,
            "max_tokens": 2048
        }
        use_json = ("json" in system_prompt.lower()) if json_mode is None else json_mode
        if use_json:
            payload["response_format"] = {"type": "json_object"}
        start = time.monotonic()
        max_bytes = self.settings.LLM_MAX_RESPONSE_CHARACTERS * 8 + 65536
        async with httpx.AsyncClient(timeout=self.settings.LLM_TIMEOUT_SECONDS, follow_redirects=False) as client:
            async with client.stream("POST", self.BASE_URL, headers=headers, json=payload) as resp:
                if resp.status_code != 200:
                    if resp.status_code == 429:
                        raw_retry = resp.headers.get("retry-after")
                        try:
                            retry_after = float(raw_retry) if raw_retry is not None else None
                        except ValueError:
                            retry_after = None
                        raise RateLimitError("ai_rate_limited", retry_after=retry_after)
                    raise RuntimeError("ai_provider_failed")
                body = bytearray()
                async for chunk in resp.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise RuntimeError("ai_provider_response_too_large")

        latency = (time.monotonic() - start) * 1000
        data = json.loads(body)
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return LLMResponse(
            content=content,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            latency_ms=latency,
            provider="groq",
            model=chosen_model,
            finish_reason=data["choices"][0].get("finish_reason", "unknown")
        )
