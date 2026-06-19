from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any, Protocol

import requests

from whisky_alerts.models import Candidate, MatchResult


DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"
DEFAULT_OLLAMA_MODEL = "qwen3:4b"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"


@dataclass(frozen=True)
class ClassificationResult:
    is_whisky: bool
    confidence: float
    category: str
    reason: str


class WhiskyClassifier(Protocol):
    def classify(self, candidate: Candidate, match: MatchResult) -> ClassificationResult:
        pass


class AllowAllWhiskyClassifier:
    def __init__(self, reason: str = "AI 분류가 꺼져 있어 키워드 매칭만 사용했습니다.") -> None:
        self.reason = reason

    def classify(self, candidate: Candidate, match: MatchResult) -> ClassificationResult:
        return ClassificationResult(
            is_whisky=True,
            confidence=1.0,
            category="ai_disabled",
            reason=self.reason,
        )


class OpenAIWhiskyClassifier:
    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_OPENAI_MODEL,
        timeout_seconds: int = 20,
        session: requests.Session | None = None,
        endpoint: str = OPENAI_RESPONSES_URL,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()
        self.endpoint = endpoint

    def classify(self, candidate: Candidate, match: MatchResult) -> ClassificationResult:
        response = self.session.post(
            self.endpoint,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=self._build_payload(candidate, match),
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return _parse_classification_payload(response.json())

    def _build_payload(self, candidate: Candidate, match: MatchResult) -> dict[str, Any]:
        return {
            "model": self.model,
            "store": False,
            "input": [
                {
                    "role": "system",
                    "content": _SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": _build_user_prompt(candidate, match),
                },
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "whisky_classification",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "is_whisky": {"type": "boolean"},
                            "confidence": {
                                "type": "number",
                                "minimum": 0,
                                "maximum": 1,
                            },
                            "category": {
                                "type": "string",
                                "enum": [
                                    "whisky_purchase",
                                    "whisky_stock",
                                    "whisky_sale",
                                    "not_tokyo",
                                    "want_or_lottery",
                                    "bar_or_review",
                                    "resale_or_auction",
                                    "person_or_place_name",
                                    "unrelated_product",
                                    "ambiguous",
                                ],
                            },
                            "reason": {"type": "string"},
                        },
                        "required": ["is_whisky", "confidence", "category", "reason"],
                        "additionalProperties": False,
                    },
                }
            },
        }


class OllamaWhiskyClassifier:
    def __init__(
        self,
        *,
        model: str = DEFAULT_OLLAMA_MODEL,
        base_url: str = DEFAULT_OLLAMA_BASE_URL,
        timeout_seconds: int = 90,
        session: requests.Session | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()

    def classify(self, candidate: Candidate, match: MatchResult) -> ClassificationResult:
        response = self.session.post(
            f"{self.base_url}/api/chat",
            headers={"Content-Type": "application/json"},
            json=self._build_payload(candidate, match),
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return _parse_classification_payload(response.json())

    def _build_payload(self, candidate: Candidate, match: MatchResult) -> dict[str, Any]:
        schema = _classification_schema()
        return {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"{_SYSTEM_PROMPT}\n\n"
                        "Respond with one JSON object matching this schema:\n"
                        f"{json.dumps(schema, ensure_ascii=False)}"
                    ),
                },
                {
                    "role": "user",
                    "content": _build_user_prompt(candidate, match),
                },
            ],
            "format": schema,
            "stream": False,
            "think": False,
            "keep_alive": "30m",
            "options": {
                "temperature": 0,
                "num_predict": 160,
            },
        }


def build_whisky_classifier(
    *,
    enabled: bool,
    provider: str = "ollama",
    openai_model: str = DEFAULT_OPENAI_MODEL,
    ollama_model: str = DEFAULT_OLLAMA_MODEL,
    ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL,
    timeout_seconds: int = 90,
) -> WhiskyClassifier:
    if not enabled:
        return AllowAllWhiskyClassifier("설정에서 AI 분류가 꺼져 있어 키워드 매칭만 사용했습니다.")

    selected_provider = os.environ.get("AI_PROVIDER", "").strip() or provider
    if selected_provider == "ollama":
        return OllamaWhiskyClassifier(
            model=os.environ.get("OLLAMA_MODEL", "").strip() or ollama_model,
            base_url=os.environ.get("OLLAMA_BASE_URL", "").strip() or ollama_base_url,
            timeout_seconds=timeout_seconds,
        )

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return AllowAllWhiskyClassifier(
            "AI 분류가 켜져 있지만 OPENAI_API_KEY가 없어 키워드 매칭만 사용했습니다."
        )

    selected_model = os.environ.get("OPENAI_MODEL", "").strip() or openai_model
    return OpenAIWhiskyClassifier(
        api_key=api_key,
        model=selected_model,
        timeout_seconds=timeout_seconds,
    )


def _parse_classification_payload(payload: dict[str, Any]) -> ClassificationResult:
    text = _extract_output_text(payload)
    parsed = _loads_json_object(text)
    return ClassificationResult(
        is_whisky=_coerce_bool(parsed.get("is_whisky")),
        confidence=_clamp_float(parsed.get("confidence")),
        category=str(parsed.get("category") or "ambiguous"),
        reason=str(parsed.get("reason") or ""),
    )


def _extract_output_text(payload: dict[str, Any]) -> str:
    top_level = payload.get("output_text")
    if isinstance(top_level, str) and top_level.strip():
        return top_level

    output = payload.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                    return part["text"]

    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str) and content.strip():
            return content

    message = payload.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str) and content.strip():
        return content

    response = payload.get("response")
    if isinstance(response, str) and response.strip():
        return response

    raise ValueError("AI response did not contain output text")


def _loads_json_object(text: str) -> dict[str, Any]:
    value = text.strip()
    if value.startswith("```"):
        value = value.strip("`").strip()
        if value.lower().startswith("json"):
            value = value[4:].strip()

    if not value.startswith("{"):
        start = value.find("{")
        end = value.rfind("}")
        if start != -1 and end != -1 and end > start:
            value = value[start : end + 1]

    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("OpenAI classification response was not a JSON object")
    return parsed


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "1", "whisky"}
    return bool(value)


def _clamp_float(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, number))


def _build_user_prompt(candidate: Candidate, match: MatchResult) -> str:
    posted_at = candidate.posted_at.isoformat() if candidate.posted_at else "unknown"
    return "\n".join(
        [
            f"source: {candidate.source}",
            f"url: {candidate.url}",
            f"posted_at: {posted_at}",
            f"title: {_limit(candidate.title, 300)}",
            f"text: {_limit(candidate.text, 1400)}",
            f"matched_products: {', '.join(match.products) or 'none'}",
            f"matched_purchase_terms: {', '.join(match.purchase_terms) or 'none'}",
            f"matched_tokyo_locations: {', '.join(match.locations) or 'none'}",
        ]
    )


def _limit(value: str, max_length: int) -> str:
    text = " ".join(value.split())
    if len(text) <= max_length:
        return text
    return text[: max_length - 3].rstrip() + "..."


def _classification_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "is_whisky": {"type": "boolean"},
            "confidence": {
                "type": "number",
                "minimum": 0,
                "maximum": 1,
            },
            "category": {
                "type": "string",
                "enum": [
                    "whisky_purchase",
                    "whisky_stock",
                    "whisky_sale",
                    "not_tokyo",
                    "want_or_lottery",
                    "bar_or_review",
                    "resale_or_auction",
                    "person_or_place_name",
                    "unrelated_product",
                    "ambiguous",
                ],
            },
            "reason": {"type": "string"},
        },
        "required": ["is_whisky", "confidence", "category", "reason"],
        "additionalProperties": False,
    }


_SYSTEM_PROMPT = """You classify Japanese social posts for a local whisky alert bot.
Return only JSON matching the supplied schema.

True means the post is actually about a real purchase, in-store stock, arrival, or sale of a Suntory whisky bottle in Tokyo:
- 白州 / Hakushu
- 響 / Hibiki
- 山崎 or 山﨑 / Yamazaki

False for unrelated meanings or weak buying intent, including:
- people or businesses named 山崎, music/sound/event uses of 響, places/water/bakery uses of 白州
- 響 in music/CD/record/orchestra contexts, including 放送響, 交響, タワレコ/Tower Records,
  ハイドン, モーツァルト, ブラームス, albums, live events, character goods, or store benefits
- unrelated products such as 山崎実業 goods
- bars, tasting notes, reviews, restaurants, drinking experiences
- auctions, resale, buyback, flea-market listings, lotteries, raffles, "want to buy", or "looking for"
- no concrete Tokyo purchase, sale, stock, or arrival signal

Be conservative: if ambiguous, choose false. Keep the reason concise and write it in Korean when possible."""
