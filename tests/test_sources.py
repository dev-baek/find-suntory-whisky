from datetime import datetime, timezone

from whisky_alerts.sources import (
    load_config,
    normalize_url,
    parse_rss,
    parse_static_html,
)


FETCHED_AT = datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)


def test_normalize_url_removes_fragments_and_sorts_query():
    normalized = normalize_url(
        "https://example.test/search?b=2&a=1&utm_source=x#result"
    )

    assert normalized == "https://example.test/search?a=1&b=2"


def test_parse_static_html_extracts_candidates_with_absolute_urls():
    html = """
    <html>
      <body>
        <article>
          <a href="/post/1">白州を新宿で購入</a>
          <time datetime="2026-06-18T10:30:00+00:00">2 hours ago</time>
          <p>新宿で白州を買えた。在庫少しあり。</p>
        </article>
      </body>
    </html>
    """

    candidates = parse_static_html(
        source_name="fixture-html",
        base_url="https://example.test/list",
        html=html,
        fetched_at=FETCHED_AT,
    )

    assert len(candidates) == 1
    assert candidates[0].source == "fixture-html"
    assert candidates[0].url == "https://example.test/post/1"
    assert candidates[0].title == "白州を新宿で購入"
    assert "在庫少しあり" in candidates[0].text
    assert candidates[0].posted_at == datetime(2026, 6, 18, 10, 30, tzinfo=timezone.utc)


def test_parse_rss_extracts_candidates():
    rss = """
    <rss version="2.0">
      <channel>
        <item>
          <title>響を渋谷で買った</title>
          <link>https://example.test/post/2</link>
          <description>渋谷で響を購入できた。</description>
          <pubDate>Thu, 18 Jun 2026 09:45:00 GMT</pubDate>
        </item>
      </channel>
    </rss>
    """

    candidates = parse_rss(
        source_name="fixture-rss",
        xml_text=rss,
        fetched_at=FETCHED_AT,
    )

    assert len(candidates) == 1
    assert candidates[0].source == "fixture-rss"
    assert candidates[0].url == "https://example.test/post/2"
    assert candidates[0].title == "響を渋谷で買った"
    assert candidates[0].posted_at == datetime(2026, 6, 18, 9, 45, tzinfo=timezone.utc)


def test_load_config_reads_sources(tmp_path):
    config_path = tmp_path / "sources.yml"
    config_path.write_text(
        """
poll_interval_minutes: 30
database_path: data/test.sqlite3
user_agent: test-agent
sources:
  - name: sample
    type: rss
    url: https://example.test/feed.xml
""",
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.poll_interval_minutes == 30
    assert config.database_path == "data/test.sqlite3"
    assert config.user_agent == "test-agent"
    assert len(config.sources) == 1
    assert config.sources[0].name == "sample"
    assert config.sources[0].type == "rss"
    assert config.sources[0].url == "https://example.test/feed.xml"
