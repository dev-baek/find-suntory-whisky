from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import re
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import requests
import yaml

from whisky_alerts.matcher import PRODUCT_TERMS, TOKYO_LOCATION_TERMS
from whisky_alerts.models import Candidate


@dataclass(frozen=True)
class SourceConfig:
    name: str
    type: str
    url: str


@dataclass(frozen=True)
class AppConfig:
    poll_interval_minutes: int
    lookback_hours: int
    product_terms: tuple[str, ...]
    location_terms: tuple[str, ...]
    ai_classification_enabled: bool
    ai_provider: str
    openai_model: str
    ollama_model: str
    ollama_base_url: str
    ollama_auto_pull: bool
    ai_classification_timeout_seconds: int
    ai_min_confidence: float
    translation_enabled: bool
    translation_timeout_seconds: int
    database_path: str
    user_agent: str
    sources: tuple[SourceConfig, ...]


def load_config(path: str | Path) -> AppConfig:
    with Path(path).open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    monitor = _mapping(raw.get("monitor"))
    ai = _mapping(raw.get("ai"))
    ai_ollama = _mapping(ai.get("ollama"))
    translation = _mapping(raw.get("translation"))
    storage = _mapping(raw.get("storage"))
    http = _mapping(raw.get("http"))

    sources = tuple(
        SourceConfig(
            name=str(item["name"]),
            type=str(item["type"]),
            url=_source_url(item),
        )
        for item in raw.get("sources", [])
    )
    return AppConfig(
        poll_interval_minutes=int(
            _setting(raw, monitor, "poll_interval_minutes", 30)
        ),
        lookback_hours=int(_setting(raw, monitor, "lookback_hours", 48)),
        product_terms=_terms_setting(raw, monitor, "products", PRODUCT_TERMS),
        location_terms=_terms_setting(raw, monitor, "locations", TOKYO_LOCATION_TERMS),
        ai_classification_enabled=bool(
            _setting(raw, ai, "classification_enabled", raw.get("ai_classification_enabled", True))
        ),
        ai_provider=str(_setting(raw, ai, "provider", raw.get("ai_provider", "ollama"))),
        openai_model=str(
            _setting(
                raw,
                ai,
                "openai_model",
                raw.get("openai_model", raw.get("ai_classification_model", "gpt-5.4-mini")),
            )
        ),
        ollama_model=str(
            ai_ollama.get("model", raw.get("ollama_model", "qwen3:4b"))
        ),
        ollama_base_url=str(
            ai_ollama.get("base_url", raw.get("ollama_base_url", "http://127.0.0.1:11434"))
        ),
        ollama_auto_pull=bool(
            ai_ollama.get("auto_pull", raw.get("ollama_auto_pull", True))
        ),
        ai_classification_timeout_seconds=int(
            _setting(
                raw,
                ai,
                "classification_timeout_seconds",
                raw.get("ai_classification_timeout_seconds", 90),
            )
        ),
        ai_min_confidence=float(
            _setting(raw, ai, "min_confidence", raw.get("ai_min_confidence", 0.65))
        ),
        translation_enabled=bool(
            _setting(raw, translation, "enabled", raw.get("translation_enabled", True))
        ),
        translation_timeout_seconds=int(
            _setting(
                raw,
                translation,
                "timeout_seconds",
                raw.get("translation_timeout_seconds", 8),
            )
        ),
        database_path=str(
            _setting(raw, storage, "database_path", raw.get("database_path", "data/whisky_alerts.sqlite3"))
        ),
        user_agent=str(
            _setting(raw, http, "user_agent", raw.get("user_agent", "find-suntory-whisky/0.1"))
        ),
        sources=sources,
    )


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def _setting(raw: dict, section: dict, key: str, default):
    if key in section:
        return section[key]
    if key in raw:
        return raw[key]
    return default


def _terms_setting(raw: dict, section: dict, key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    value = section.get(key, raw.get(key, default))
    if value is None:
        return default
    if isinstance(value, str):
        return (value,)
    return tuple(str(item) for item in value)


def _source_url(item: dict) -> str:
    if "url" in item:
        return str(item["url"])

    query = item.get("query")
    if query:
        base_url = str(item.get("base_url", "https://search.yahoo.co.jp/realtime/search"))
        parts = urlsplit(base_url)
        query_pairs = parse_qsl(parts.query, keep_blank_values=True)
        query_pairs.append(("p", str(query)))
        return urlunsplit(
            (
                parts.scheme,
                parts.netloc,
                parts.path,
                urlencode(query_pairs, doseq=True),
                "",
            )
        )

    raise KeyError("source must define either url or query")


def normalize_url(url: str) -> str:
    parts = urlsplit(url)
    query_pairs = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ]
    query = urlencode(sorted(query_pairs), doseq=True)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def parse_static_html(
    *,
    source_name: str,
    base_url: str,
    html: str,
    fetched_at: datetime,
) -> list[Candidate]:
    soup = BeautifulSoup(html, "html.parser")
    yahoo_candidates = _parse_yahoo_realtime_next_data(
        source_name=source_name,
        soup=soup,
        fetched_at=fetched_at,
    )
    if yahoo_candidates:
        return yahoo_candidates

    containers = soup.find_all("article")
    if not containers:
        containers = soup.find_all("li")
    if not containers:
        containers = soup.find_all("div", attrs={"data-result": True})

    candidates: list[Candidate] = []
    seen_urls: set[str] = set()
    for container in containers:
        link = container.find("a", href=True)
        if link is None:
            continue
        url = normalize_url(urljoin(base_url, str(link["href"])))
        if url in seen_urls:
            continue
        seen_urls.add(url)

        title = _clean_text(link.get_text(" ", strip=True))
        text = _clean_text(container.get_text(" ", strip=True))
        posted_at = _parse_time_element(container)
        candidates.append(
            Candidate(
                source=source_name,
                url=url,
                title=title,
                text=text,
                posted_at=posted_at,
                fetched_at=fetched_at,
            )
        )
    return candidates


def _parse_yahoo_realtime_next_data(
    *,
    source_name: str,
    soup: BeautifulSoup,
    fetched_at: datetime,
) -> list[Candidate]:
    script = soup.find("script", id="__NEXT_DATA__")
    if script is None or not script.string:
        return []

    try:
        data = json.loads(script.string)
    except json.JSONDecodeError:
        return []

    entries = (
        data.get("props", {})
        .get("pageProps", {})
        .get("pageData", {})
        .get("timeline", {})
        .get("entry", [])
    )
    if not isinstance(entries, list):
        return []

    candidates: list[Candidate] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        url = entry.get("url")
        created_at = entry.get("createdAt")
        text = _clean_yahoo_text(entry.get("displayTextBody") or entry.get("displayText") or "")
        if not url or not text:
            continue

        name = _clean_text(str(entry.get("name") or "Yahoo realtime result"))
        screen_name = _clean_text(str(entry.get("screenName") or ""))
        title = f"{name} (@{screen_name})" if screen_name else name
        candidates.append(
            Candidate(
                source=source_name,
                url=normalize_url(str(url)),
                title=title,
                text=text,
                posted_at=_parse_epoch_seconds(created_at),
                fetched_at=fetched_at,
            )
        )
    return candidates


def parse_rss(*, source_name: str, xml_text: str, fetched_at: datetime) -> list[Candidate]:
    root = ET.fromstring(xml_text)
    candidates: list[Candidate] = []

    rss_items = root.findall(".//item")
    if rss_items:
        for item in rss_items:
            title = _node_text(item, "title")
            link = _node_text(item, "link")
            description = _strip_html(_node_text(item, "description"))
            posted_at = _parse_datetime(_node_text(item, "pubDate"))
            if link:
                candidates.append(
                    Candidate(
                        source=source_name,
                        url=normalize_url(link),
                        title=title,
                        text=description or title,
                        posted_at=posted_at,
                        fetched_at=fetched_at,
                    )
                )
        return candidates

    for entry in _atom_entries(root):
        title = _child_text(entry, "title")
        link = _atom_link(entry)
        summary = _strip_html(_child_text(entry, "summary") or _child_text(entry, "content"))
        posted_at = _parse_datetime(_child_text(entry, "updated") or _child_text(entry, "published"))
        if link:
            candidates.append(
                Candidate(
                    source=source_name,
                    url=normalize_url(link),
                    title=title,
                    text=summary or title,
                    posted_at=posted_at,
                    fetched_at=fetched_at,
                )
            )
    return candidates


def fetch_source(
    source: SourceConfig,
    *,
    user_agent: str,
    fetched_at: datetime | None = None,
    timeout_seconds: int = 15,
    session: requests.Session | None = None,
) -> list[Candidate]:
    http = session or requests.Session()
    response = http.get(source.url, headers={"User-Agent": user_agent}, timeout=timeout_seconds)
    response.raise_for_status()
    fetched = fetched_at or datetime.now(timezone.utc)

    if source.type == "rss":
        return parse_rss(source_name=source.name, xml_text=response.text, fetched_at=fetched)
    if source.type in {"static_html", "search_html"}:
        return parse_static_html(
            source_name=source.name,
            base_url=source.url,
            html=response.text,
            fetched_at=fetched,
        )
    raise ValueError(f"Unsupported source type: {source.type}")


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _strip_html(value: str) -> str:
    if not value:
        return ""
    return _clean_text(BeautifulSoup(value, "html.parser").get_text(" ", strip=True))


def _clean_yahoo_text(value: str) -> str:
    return _clean_text(
        value.replace("\tSTART\t", " ")
        .replace("\tEND\t", " ")
        .replace("START", " ")
        .replace("END", " ")
    )


def _parse_epoch_seconds(value) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc)
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _parse_time_element(container) -> datetime | None:
    time_node = container.find("time")
    if time_node is None:
        return None
    raw = time_node.get("datetime") or time_node.get_text(" ", strip=True)
    return _parse_datetime(str(raw))


def _parse_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    value = raw.strip()
    if not value:
        return None
    try:
        return _ensure_aware(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        pass
    try:
        return _ensure_aware(parsedate_to_datetime(value))
    except (TypeError, ValueError, IndexError):
        return None


def _ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _node_text(node: ET.Element, tag: str) -> str:
    child = node.find(tag)
    return child.text.strip() if child is not None and child.text else ""


def _child_text(node: ET.Element, local_name: str) -> str:
    for child in node:
        if child.tag.rsplit("}", 1)[-1] == local_name and child.text:
            return child.text.strip()
    return ""


def _atom_link(node: ET.Element) -> str:
    for child in node:
        if child.tag.rsplit("}", 1)[-1] == "link":
            href = child.attrib.get("href")
            if href:
                return href
    return ""


def _atom_entries(root: ET.Element) -> Iterable[ET.Element]:
    return (node for node in root.iter() if node.tag.rsplit("}", 1)[-1] == "entry")
