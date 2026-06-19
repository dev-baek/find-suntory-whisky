from whisky_alerts.translator import GoogleTranslateClient, NullTranslator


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

    def get(self, url, params, timeout):
        self.calls.append((url, params, timeout))
        return FakeResponse(self.payload)


def test_google_translate_client_returns_korean_text():
    session = FakeSession([[["신주쿠에서 하쿠슈를 살 수 있었다.", "新宿で白州を買えた。"]]])
    client = GoogleTranslateClient(session=session, timeout_seconds=3)

    translated = client.translate_ja_to_ko("新宿で白州を買えた。")

    assert translated == "신주쿠에서 하쿠슈를 살 수 있었다."
    assert session.calls[0][1]["sl"] == "ja"
    assert session.calls[0][1]["tl"] == "ko"
    assert session.calls[0][1]["q"] == "新宿で白州を買えた。"


def test_null_translator_returns_empty_string():
    assert NullTranslator().translate_ja_to_ko("新宿で白州を買えた。") == ""
