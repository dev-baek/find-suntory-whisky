from __future__ import annotations

from typing import Protocol

import requests


class Translator(Protocol):
    def translate_ja_to_ko(self, text: str) -> str:
        pass


class NullTranslator:
    def translate_ja_to_ko(self, text: str) -> str:
        return ""


class GoogleTranslateClient:
    ENDPOINT = "https://translate.googleapis.com/translate_a/single"

    def __init__(
        self,
        *,
        session: requests.Session | None = None,
        timeout_seconds: int = 8,
    ) -> None:
        self.session = session or requests.Session()
        self.timeout_seconds = timeout_seconds

    def translate_ja_to_ko(self, text: str) -> str:
        if not text.strip():
            return ""
        response = self.session.get(
            self.ENDPOINT,
            params={
                "client": "gtx",
                "sl": "ja",
                "tl": "ko",
                "dt": "t",
                "q": text,
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        return _extract_translation(payload)


def _extract_translation(payload) -> str:
    parts: list[str] = []
    if not isinstance(payload, list) or not payload:
        return ""
    for segment in payload[0] or []:
        if isinstance(segment, list) and segment and isinstance(segment[0], str):
            parts.append(segment[0])
    return "".join(parts).strip()
