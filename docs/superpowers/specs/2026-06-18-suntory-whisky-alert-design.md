# Suntory Whisky Alert Design

## Goal

Build a local macOS command-line service that monitors public web sources every 30 minutes and alerts the user when a recent post says that Hakushu, Hibiki, or Yamazaki whisky was bought or found for sale in Tokyo.

## User Requirements

- The user starts the service from the project root with `./start`.
- The service runs locally on macOS.
- The service checks sources every 30 minutes.
- Only posts from the last 48 hours are eligible.
- A matching post must mention one of `白州`, `響`, `山崎`, `山﨑`, `Hakushu`, `Hibiki`, or `Yamazaki`.
- A matching post must include Tokyo purchase or availability context.
- When a match is found, the user receives a macOS notification.
- The alert includes the post URL and a short summary.
- Duplicate URLs must not trigger repeated notifications.

## Source Strategy

The first version uses a source adapter model. Each source adapter returns normalized candidates with:

- `source`
- `url`
- `title`
- `text`
- `posted_at`
- `fetched_at`

Initial adapters:

1. Search-result adapter for public web search URLs configured in `config/sources.yml`.
2. RSS/Atom adapter for feeds that expose recent posts.
3. Static HTML adapter for public pages with date-bearing entries.

X and Instagram are treated as high-risk sources. The first implementation does not automate login, bypass CAPTCHA, use private session cookies, or mimic private mobile APIs. It can monitor public search results or public pages if configured, but those adapters are isolated so they can later be replaced by official APIs. X Developer Policy requires approved use cases, rate limit compliance, and restrictions on content redistribution. General crawling should also respect robots.txt under RFC 9309.

## Matching Rules

The matcher is deterministic and conservative.

Product terms:

- `白州`
- `響`
- `山崎`
- `山﨑`
- `Hakushu`
- `Hibiki`
- `Yamazaki`

Purchase and availability terms:

- `買えた`
- `買った`
- `購入`
- `売ってた`
- `売っている`
- `在庫`
- `入荷`
- `見つけた`
- `発見`
- `販売`

Tokyo location terms:

- `東京`
- `都内`
- `新宿`
- `渋谷`
- `池袋`
- `銀座`
- `上野`
- `秋葉原`
- `品川`
- `東京駅`
- `有楽町`
- `町田`
- `吉祥寺`
- `中野`
- `立川`
- `八王子`
- `六本木`
- `赤坂`
- `日本橋`
- `浅草`
- `押上`
- `錦糸町`

Negative terms:

- `欲しい`
- `探してる`
- `買いたい`
- `飲んだ`
- `レビュー`
- `バー`
- `抽選`
- `応募`
- `買取`
- `転売`
- `オークション`
- `メルカリ`

A candidate is alertable when:

- Its `posted_at` is known and within 48 hours.
- It contains at least one product term.
- It contains at least one purchase or availability term.
- It contains at least one Tokyo location term.
- It does not primarily match negative intent.

## Data Storage

Use SQLite at `data/whisky_alerts.sqlite3`.

Tables:

- `seen_items`: one row per normalized URL, used for deduplication.
- `alerts`: one row per sent alert, including source, URL, summary, matched terms, posted time, and sent time.
- `runs`: one row per crawler run, including start time, end time, source count, candidate count, alert count, and error count.

## Notification Design

Use macOS `osascript` for the first version because it is available by default.

Notification title:

`Suntory whisky found: <product>`

Notification body:

`<location> / <relative time> / <short summary>`

The terminal also prints:

- source
- URL
- summary
- matched product/location terms

Because basic AppleScript notifications do not reliably open arbitrary URLs when clicked without a signed app, the URL is always printed to the terminal and stored in SQLite.

## Runtime Design

The runtime is a Python CLI.

`./start` does the following:

1. Creates `.venv` if missing.
2. Installs Python dependencies from `requirements.txt`.
3. Runs `python -m whisky_alerts`.

The Python app:

1. Loads `config/sources.yml`.
2. Initializes SQLite.
3. Runs one crawl immediately.
4. Sleeps until the next 30-minute interval.
5. Repeats until interrupted.

## Error Handling

- Source failures are isolated. One broken source does not stop the whole run.
- HTTP requests use timeouts.
- The app uses a descriptive user agent.
- The app stores run errors in `runs`.
- If a page has no parseable timestamp, the candidate is skipped unless a source-specific adapter can infer recency safely.
- Duplicate URLs are marked as seen before notification only after a successful alert send.

## Testing

Tests cover:

- Product, purchase, Tokyo, and negative keyword matching.
- 48-hour date filtering.
- Summary generation.
- URL normalization and deduplication.
- SQLite repository behavior.
- Source adapter parsing from static HTML fixtures.
- CLI one-shot mode used by tests.

Network crawling itself is not required for unit tests. Tests use fixtures and local sample data.

## Out Of Scope For MVP

- A web dashboard.
- Auto-start on login through launchd.
- CAPTCHA solving.
- Login automation for X or Instagram.
- Proxy rotation or rate-limit evasion.
- Clickable notification deep links through a signed macOS app.
- Multi-user support.

