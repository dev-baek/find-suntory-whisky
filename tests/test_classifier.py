from datetime import datetime, timezone

from whisky_alerts.classifier import (
    OllamaWhiskyClassifier,
    OpenAIWhiskyClassifier,
    build_whisky_classifier,
)
from whisky_alerts.models import Candidate, MatchResult


NOW = datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def post(self, url, headers, json, timeout):
        self.calls.append((url, headers, json, timeout))
        return FakeResponse(self.payload)


def make_candidate() -> Candidate:
    return Candidate(
        source="fixture",
        url="https://example.test/post/1",
        title="白州を新宿で購入",
        text="新宿で白州を買えた。在庫少しあり。",
        posted_at=NOW,
        fetched_at=NOW,
    )


def make_match() -> MatchResult:
    return MatchResult(
        is_match=True,
        summary="新宿で白州を買えた。在庫少しあり。",
        products=("白州",),
        purchase_terms=("買えた",),
        locations=("新宿",),
    )


def test_openai_classifier_returns_structured_result():
    session = FakeSession(
        {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": (
                                '{"is_whisky": true, "confidence": 0.92, '
                                '"category": "whisky_purchase", '
                                '"reason": "도쿄 매장에서 하쿠슈 재고 구매를 말합니다."}'
                            ),
                        }
                    ],
                }
            ]
        }
    )
    classifier = OpenAIWhiskyClassifier(
        api_key="test-key",
        model="gpt-test",
        session=session,
        timeout_seconds=7,
    )

    result = classifier.classify(make_candidate(), make_match())

    assert result.is_whisky is True
    assert result.confidence == 0.92
    assert result.category == "whisky_purchase"
    assert "하쿠슈" in result.reason

    url, headers, payload, timeout = session.calls[0]
    assert url == "https://api.openai.com/v1/responses"
    assert headers["Authorization"] == "Bearer test-key"
    assert payload["model"] == "gpt-test"
    assert payload["store"] is False
    assert payload["text"]["format"]["type"] == "json_schema"
    assert "白州を新宿で購入" in payload["input"][1]["content"]
    assert timeout == 7


def test_openai_classifier_accepts_top_level_output_text():
    session = FakeSession(
        {
            "output_text": (
                '{"is_whisky": false, "confidence": 0.81, '
                '"category": "unrelated_product", '
                '"reason": "山崎実業の収納商品の購入で、ウイスキーではありません。"}'
            )
        }
    )
    classifier = OpenAIWhiskyClassifier(
        api_key="test-key",
        model="gpt-test",
        session=session,
    )

    result = classifier.classify(make_candidate(), make_match())

    assert result.is_whisky is False
    assert result.confidence == 0.81
    assert result.category == "unrelated_product"


def test_ollama_classifier_returns_structured_result():
    session = FakeSession(
        {
            "message": {
                "role": "assistant",
                "content": (
                    '{"is_whisky": true, "confidence": 0.88, '
                    '"category": "whisky_stock", '
                    '"reason": "신주쿠 매장에 하쿠슈 입고가 있었다는 내용입니다."}'
                ),
            }
        }
    )
    classifier = OllamaWhiskyClassifier(
        model="qwen-test",
        base_url="http://localhost:11434",
        session=session,
        timeout_seconds=9,
    )

    result = classifier.classify(make_candidate(), make_match())

    assert result.is_whisky is True
    assert result.confidence == 0.88
    assert result.category == "whisky_stock"
    assert "하쿠슈" in result.reason

    url, headers, payload, timeout = session.calls[0]
    assert url == "http://localhost:11434/api/chat"
    assert headers == {"Content-Type": "application/json"}
    assert payload["model"] == "qwen-test"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["keep_alive"] == "30m"
    assert payload["format"]["type"] == "object"
    assert payload["options"]["temperature"] == 0
    assert payload["options"]["num_predict"] == 160
    assert "白州を新宿で購入" in payload["messages"][1]["content"]
    assert timeout == 9


def test_build_whisky_classifier_uses_ollama_without_openai_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    classifier = build_whisky_classifier(
        enabled=True,
        provider="ollama",
        openai_model="gpt-test",
        ollama_model="qwen-test",
        ollama_base_url="http://localhost:11434",
        timeout_seconds=5,
    )

    assert isinstance(classifier, OllamaWhiskyClassifier)
    assert classifier.model == "qwen-test"
