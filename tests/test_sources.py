from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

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


def test_parse_static_html_extracts_yahoo_realtime_next_data():
    html = """
    <html>
      <body>
        <script id="__NEXT_DATA__" type="application/json">
        {
          "props": {
            "pageProps": {
              "pageData": {
                "timeline": {
                  "entry": [
                    {
                      "id": "2062672069687742873",
                      "url": "https://x.com/Kazu318hockey/status/2062672069687742873?utm_source=yjrealtime&utm_medium=search",
                      "name": "Kazu",
                      "screenName": "Kazu318hockey",
                      "createdAt": 1780614318,
                      "displayTextBody": "山崎は出遅れて買えなかったけど 今朝\\tSTART\\t新宿\\tEND\\tのNEWDAYSで\\tSTART\\t白州入荷\\tEND\\tしてました！"
                    }
                  ]
                }
              }
            }
          }
        }
        </script>
      </body>
    </html>
    """

    candidates = parse_static_html(
        source_name="yahoo-realtime-hakushu",
        base_url="https://search.yahoo.co.jp/realtime/search?p=x",
        html=html,
        fetched_at=FETCHED_AT,
    )

    assert len(candidates) == 1
    assert candidates[0].source == "yahoo-realtime-hakushu"
    assert candidates[0].url == "https://x.com/Kazu318hockey/status/2062672069687742873"
    assert candidates[0].title == "Kazu (@Kazu318hockey)"
    assert candidates[0].text == "山崎は出遅れて買えなかったけど 今朝 新宿 のNEWDAYSで 白州入荷 してました！"
    assert candidates[0].posted_at == datetime.fromtimestamp(1780614318, tz=timezone.utc)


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
lookback_hours: 8760
ai_classification_enabled: true
ai_provider: ollama
openai_model: gpt-5.4-mini
ollama_model: qwen3:4b
ollama_base_url: http://127.0.0.1:11434
ollama_auto_pull: true
ai_classification_timeout_seconds: 11
ai_min_confidence: 0.7
translation_enabled: true
translation_timeout_seconds: 5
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
    assert config.lookback_hours == 8760
    assert config.ai_classification_enabled is True
    assert config.ai_provider == "ollama"
    assert config.openai_model == "gpt-5.4-mini"
    assert config.ollama_model == "qwen3:4b"
    assert config.ollama_base_url == "http://127.0.0.1:11434"
    assert config.ollama_auto_pull is True
    assert config.ai_classification_timeout_seconds == 11
    assert config.ai_min_confidence == 0.7
    assert config.translation_enabled is True
    assert config.translation_timeout_seconds == 5
    assert config.database_path == "data/test.sqlite3"
    assert config.user_agent == "test-agent"
    assert len(config.sources) == 1
    assert config.sources[0].name == "sample"
    assert config.sources[0].type == "rss"
    assert config.sources[0].url == "https://example.test/feed.xml"


def test_load_config_reads_grouped_settings_and_source_queries(tmp_path):
    config_path = tmp_path / "sources.yml"
    config_path.write_text(
        """
monitor:
  poll_interval_minutes: 30
  lookback_hours: 168
  products: [白州, 響, 山崎, 山﨑]
  locations: [東京, 都内, 新宿, 渋谷, 池袋]
ai:
  classification_enabled: true
  provider: ollama
  openai_model: gpt-5.4-mini
  ollama:
    model: qwen3:4b
    base_url: http://127.0.0.1:11434
    auto_pull: true
  classification_timeout_seconds: 11
  min_confidence: 0.7
translation:
  enabled: true
  timeout_seconds: 5
storage:
  database_path: data/test.sqlite3
http:
  user_agent: test-agent
sources:
  - name: sample-search
    type: search_html
    query: "白州 (買えた OR 購入) (東京 OR 新宿)"
""",
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.poll_interval_minutes == 30
    assert config.lookback_hours == 168
    assert config.product_terms == ("白州", "響", "山崎", "山﨑")
    assert config.location_terms == ("東京", "都内", "新宿", "渋谷", "池袋")
    assert config.ai_classification_enabled is True
    assert config.ai_provider == "ollama"
    assert config.openai_model == "gpt-5.4-mini"
    assert config.ollama_model == "qwen3:4b"
    assert config.ollama_base_url == "http://127.0.0.1:11434"
    assert config.ollama_auto_pull is True
    assert config.ai_classification_timeout_seconds == 11
    assert config.ai_min_confidence == 0.7
    assert config.translation_enabled is True
    assert config.translation_timeout_seconds == 5
    assert config.database_path == "data/test.sqlite3"
    assert config.user_agent == "test-agent"
    assert config.sources[0].name == "sample-search"
    assert config.sources[0].type == "search_html"
    assert urlsplit(config.sources[0].url).netloc == "search.yahoo.co.jp"
    assert parse_qs(urlsplit(config.sources[0].url).query)["p"] == [
        "白州 (買えた OR 購入) (東京 OR 新宿)"
    ]
