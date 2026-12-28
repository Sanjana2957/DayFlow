import json
import logging
import re
import time
from typing import Any, Dict, List, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.monitoring.metrics import AI_ERRORS_TOTAL, LLM_TOKENS_TOTAL

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


class AIServiceError(Exception):
    """Base error for Groq AI service failures."""


class AINotConfiguredError(AIServiceError):
    """Raised when GROQ_API_KEY is missing or placeholder."""


class AIRateLimitError(AIServiceError):
    """Raised when Groq returns HTTP 429 after retries."""


class AIResponseValidationError(AIServiceError):
    """Raised when Groq returns malformed or schema-invalid JSON."""


def _safe_error_details(response: httpx.Response, api_key: str) -> str:
    try:
        body = response.json()
    except ValueError:
        body = {"message": response.text}

    error = body.get("error", body) if isinstance(body, dict) else {}
    if not isinstance(error, dict):
        error = {}

    details = [
        str(error[field])
        for field in ("type", "code", "message")
        if error.get(field) is not None
    ]
    message = " | ".join(details) or "No structured error details were returned."
    if api_key:
        message = message.replace(api_key, "[REDACTED]")
    message = re.sub(r"(?i)(bearer\s+)\S+", r"\1[REDACTED]", message)
    message = re.sub(r"(?i)gsk_[A-Za-z0-9_-]+", "[REDACTED_KEY]", message)
    message = re.sub(r"[\r\n\t]+", " ", message)
    return message[:600]


def _record_token_usage(data: Dict[str, Any], model: str) -> None:
    """Record LLM token counts only when valid integer usage data is returned."""
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return
    mapping = (
        ("prompt_tokens", "input"),
        ("completion_tokens", "output"),
        ("total_tokens", "total"),
    )
    for field, token_type in mapping:
        value = usage.get(field)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            LLM_TOKENS_TOTAL.labels(
                provider="groq",
                model=model,
                token_type=token_type,
            ).inc(value)


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    text = raw_text.strip()
    # Strip optional markdown code fences if a model adds them
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise AIResponseValidationError("AI response did not contain valid JSON.") from exc
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError as inner_exc:
            raise AIResponseValidationError("AI response JSON could not be parsed.") from inner_exc
    if not isinstance(parsed, dict):
        raise AIResponseValidationError("AI response JSON must be an object.")
    return parsed


class GroqClient:
    """Centralized, safe Groq Cloud API client with retry and Pydantic validation."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def is_configured(self) -> bool:
        return self.settings.is_groq_configured

    def complete_structured(
        self,
        system_prompt: str,
        user_content: str,
        response_model: Type[T],
    ) -> T:
        if not self.is_configured:
            AI_ERRORS_TOTAL.labels(provider="groq", error_type="not_configured").inc()
            raise AINotConfiguredError("GROQ_API_KEY is not configured.")

        headers = {
            "Authorization": f"Bearer {self.settings.groq_api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.settings.groq_model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }

        max_attempts = max(1, int(self.settings.groq_max_retries) + 1)
        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                with httpx.Client(timeout=self.settings.groq_timeout_seconds) as client:
                    response = client.post(GROQ_CHAT_URL, headers=headers, json=payload)

                if response.status_code == 429:
                    details = _safe_error_details(response, self.settings.groq_api_key)
                    logger.warning("Groq API request failed (HTTP 429): %s", details)
                    last_error = AIRateLimitError(
                        f"Groq API rate limit reached: {details}"
                    )
                    if attempt < max_attempts:
                        time.sleep(min(0.5 * attempt, 1.5))
                        continue
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="rate_limit").inc()
                    raise last_error

                if response.status_code >= 500:
                    details = _safe_error_details(response, self.settings.groq_api_key)
                    logger.warning(
                        "Groq API request failed (HTTP %d): %s",
                        response.status_code,
                        details,
                    )
                    last_error = AIServiceError(
                        f"Groq API returned HTTP {response.status_code}: {details}"
                    )
                    if attempt < max_attempts:
                        time.sleep(min(0.5 * attempt, 1.5))
                        continue
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="http_5xx").inc()
                    raise last_error

                if response.status_code >= 400:
                    details = _safe_error_details(response, self.settings.groq_api_key)
                    logger.warning(
                        "Groq API request failed (HTTP %d): %s",
                        response.status_code,
                        details,
                    )
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="http_4xx").inc()
                    raise AIServiceError(
                        f"Groq API rejected request (HTTP {response.status_code}): {details}"
                    )

                try:
                    data = response.json()
                except ValueError as exc:
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="validation_error").inc()
                    raise AIResponseValidationError(
                        "Groq API returned a response that was not valid JSON."
                    ) from exc
                if not isinstance(data, dict):
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="validation_error").inc()
                    raise AIResponseValidationError("Groq API response must be a JSON object.")

                _record_token_usage(data, self.settings.groq_model)

                choices = data.get("choices")
                if (
                    not isinstance(choices, list)
                    or not choices
                    or not isinstance(choices[0], dict)
                ):
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="validation_error").inc()
                    raise AIResponseValidationError(
                        "Groq API response did not contain a valid choice."
                    )
                message = choices[0].get("message")
                if not isinstance(message, dict):
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="validation_error").inc()
                    raise AIResponseValidationError("Groq API choice did not contain a valid message.")
                content = message.get("content")
                if not isinstance(content, str) or not content.strip():
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="validation_error").inc()
                    raise AIResponseValidationError(
                        "Groq API message did not contain structured content."
                    )
                try:
                    parsed = _extract_json_object(content)
                except AIResponseValidationError:
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="validation_error").inc()
                    raise
                try:
                    return response_model.model_validate(parsed)
                except ValidationError as exc:
                    AI_ERRORS_TOTAL.labels(provider="groq", error_type="validation_error").inc()
                    raise AIResponseValidationError(
                        "Groq API returned JSON that failed schema validation."
                    ) from exc

            except (httpx.TimeoutException, httpx.TransportError) as exc:
                error_type = "timeout" if isinstance(exc, httpx.TimeoutException) else "network_error"
                last_error = AIServiceError(f"Groq network error: {type(exc).__name__}")
                if attempt < max_attempts:
                    time.sleep(min(0.5 * attempt, 1.5))
                    continue
                AI_ERRORS_TOTAL.labels(provider="groq", error_type=error_type).inc()
                raise last_error from exc

        raise last_error or AIServiceError("Groq request failed.")
