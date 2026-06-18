from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import requests
import yaml

from whisky_alerts.models import Candidate


@dataclass(frozen=True)
class SourceConfig:
    name: str
    type: str
    url: str


@dataclass(frozen=True)
class AppConfig:
    poll_interval_minutes: int
    database_path: str
    user_agent: str
    sources: tuple[SourceConfig, ...]


def load_config(path: str | Path) -> AppConfig:
    with Path(path).open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    sources = tuple(
        SourceConfig(
            name=str(item["name"]),
            type=str(item["type"]),
            url=str(item["url"]),
        )
        for item in raw.get("sources", [])
    )
    return AppConfig(
        poll_interval_minutes=int(raw.get("poll_interval_minutes", 30)),
        database_path=str(raw.get("database_path", "data/whisky_alerts.sqlite3")),
        user_agent=str(raw.get("user_agent", "find-suntory-whisky/0.1")),
        sources=sources,
    )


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
