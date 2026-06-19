# Find Suntory Whisky

도쿄에서 `白州`(하쿠슈), `響`(히비키), `山崎` / `山﨑`(야마자키) 구매/입고 제보를 찾아 macOS 알림으로 알려주는 로컬 모니터링 도구입니다.

기본 설정은 Yahoo Japan 실시간 검색 페이지를 30분마다 확인하고, 최근 7일 안의 글 중 도쿄에서 산토리 위스키를 샀거나 재고를 봤을 가능성이 높은 글만 골라냅니다. 알림에는 게시글 주소, 일본어 원문 요약, 한국어 번역, 로컬 AI 판정이 함께 표시됩니다. 알림을 클릭하면 Google Chrome으로 원문 글을 엽니다.

## GitHub Description

```text
Local macOS alerts for recent Tokyo Suntory whisky purchase and stock reports.
```

## 주요 기능

- Yahoo Japan 실시간 검색 기반 게시글 수집
- `白州`, `響`, `山崎` / `山﨑` 및 영문 제품명 감지
- 도쿄 지역 키워드 감지
- 최근 7일 게시물만 허용
- 로컬 Ollama 모델로 실제 위스키 구매/입고 글인지 추가 판정
- 일본어 원문 요약과 한국어 번역 출력
- macOS 네이티브 알림 표시
- 알림 클릭 시 Google Chrome에서 원문 URL 열기
- 이미 알림 보낸 URL은 SQLite DB에 저장해 중복 알림 방지
- 터미널 로그에 `JST` 시간 표시

## 요구사항

- macOS
- Python 3.11 이상
- Homebrew 권장
- Google Chrome 권장
- 로컬 AI를 사용할 경우 Ollama

## 빠른 시작

```bash
git clone https://github.com/dev-baek/find-suntory-whisky.git
cd find-suntory-whisky
./start
```

`./start`를 실행하면 즉시 한 번 확인한 뒤, 기본 설정 기준 30분마다 반복합니다.

## `./start`가 준비하는 것

처음 실행하면 아래 항목을 자동으로 준비합니다.

- `.venv`: 프로젝트 폴더 안에 만드는 Python 가상환경
- Python 패키지: `requirements.txt`의 `beautifulsoup4`, `PyYAML`, `requests`, `pytest`
- Ollama: `ollama` 명령이 없고 Homebrew가 있으면 `brew install ollama` 시도
- Ollama 모델: 기본 모델 `qwen3:4b`가 없으면 `ollama pull qwen3:4b` 실행
- macOS 알림 앱: `~/Library/Application Support/Whisky Alert/Whisky Alert Notifier.app`

직접 미리 준비하고 싶다면:

```bash
brew install ollama
ollama pull qwen3:4b
```

## 실행법

기본 실행:

```bash
./start
```

한 번만 실행하고 종료:

```bash
./start --once
```

macOS 알림 없이 터미널 출력만 확인:

```bash
./start --once --notify console
```

계속 실행하되 터미널 출력만 사용:

```bash
./start --notify console
```

다른 설정 파일 사용:

```bash
./start --config config/sources.yml
```

## 설정

설정 파일은 `config/sources.yml`입니다.

주요 섹션:

- `monitor.poll_interval_minutes`: 반복 확인 주기입니다. 기본값은 `30`분입니다.
- `monitor.lookback_hours`: 최근 몇 시간 안의 글을 볼지 정합니다. 기본값은 `168`시간, 즉 7일입니다.
- `monitor.products`: 최종 MATCH에 허용할 제품명입니다.
- `monitor.locations`: 최종 MATCH에 허용할 도쿄 지역 키워드입니다.
- `ai.classification_enabled`: AI로 실제 구매/입고 글인지 한 번 더 거를지 정합니다.
- `ai.provider`: 기본값은 `ollama`입니다. 로컬 AI를 사용하므로 OpenAI API 키가 필요 없습니다.
- `ai.ollama.model`: 기본 로컬 모델은 `qwen3:4b`입니다.
- `ai.min_confidence`: AI가 실제 위스키 글이라고 판단해야 하는 최소 신뢰도입니다.
- `translation.enabled`: 일본어 원문을 한국어로 번역할지 정합니다.
- `storage.database_path`: 중복 알림 방지용 SQLite DB 위치입니다.
- `sources`: 실제로 긁어올 검색/RSS/HTML 소스 목록입니다.

`sources`에는 긴 인코딩 URL 대신 읽기 쉬운 `query`를 쓸 수 있습니다.

```yaml
sources:
  - name: yahoo-realtime-hakushu
    type: search_html
    query: "白州 (買えた OR 買った OR 購入 OR 在庫 OR 入荷) (東京 OR 都内 OR 新宿 OR 渋谷 OR 池袋)"
```

OpenAI를 쓰고 싶다면 `config/sources.yml`에서 `ai.provider: openai`로 바꾸고, 프로젝트 루트에 `.env` 파일을 만들어 API 키를 넣습니다.

```bash
OPENAI_API_KEY=your_api_key_here
```

## 알림 기준

기본 설정은 아래 조건을 모두 만족하는 글을 알림 후보로 봅니다.

- 제품명: `白州`, `響`, `山崎`, `山﨑`, `Hakushu`, `Hibiki`, `Yamazaki`
- 구매/입고 문맥: `買えた`, `買った`, `購入`, `在庫`, `入荷` 등
- 도쿄 지역 문맥: `東京`, `都内`, `新宿`, `渋谷`, `池袋` 등
- 게시 시각: 최근 7일 이내
- AI 판정: 기본 confidence `0.65` 이상

크롤링 중 터미널에는 아래처럼 시간이 붙은 로그가 표시됩니다.

```text
2026-06-19 09:18:18 JST [SCAN] checking 3 sources lookback_hours=168
2026-06-19 09:18:24 JST [MATCH] source=yahoo-realtime-yamazaki products=山崎 locations=池袋 url=https://x.com/...
2026-06-19 09:18:24 JST [ALERT] Suntory whisky found: 山崎
```

## 데이터와 생성 파일

런타임 데이터는 Git에 올리지 않고 로컬에만 저장됩니다.

- `data/whisky_alerts.sqlite3`: 이미 본 URL, 보낸 알림, 실행 요약
- `data/notification-state/`: macOS 알림 클릭 처리를 위한 임시 상태 파일
- `data/ollama.log`: 로컬 Ollama 서버를 자동 시작할 때 남을 수 있는 로그
- `~/Library/Application Support/Whisky Alert/Whisky Alert Notifier.app`: 클릭 가능한 macOS 알림 앱

중복 알림을 다시 받고 싶으면 실행을 멈춘 뒤 아래 파일을 삭제합니다.

```bash
rm data/whisky_alerts.sqlite3
```

## 문제 해결

알림이 오지 않을 때:

- `./start --once --notify console`로 터미널에 `[MATCH]`가 찍히는지 확인합니다.
- macOS `시스템 설정 > 알림 > Whisky Alert Notifier`에서 알림 허용이 켜져 있는지 확인합니다.
- `data/whisky_alerts.sqlite3`에 이미 본 URL로 저장되어 있으면 중복 알림은 스킵됩니다.

알림 클릭 시 Chrome이 열리지 않을 때:

- Google Chrome이 설치되어 있는지 확인합니다.
- macOS가 `Whisky Alert Notifier`의 자동화 권한을 묻는 경우 허용합니다.

AI 판정이 너무 느릴 때:

- `config/sources.yml`의 `ai.classification_timeout_seconds` 값을 조정합니다.
- 더 작은 Ollama 모델을 쓰려면 `ai.ollama.model`을 바꿉니다.

## 테스트

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q
```

가상환경이 아직 없다면 먼저 한 번 실행하세요.

```bash
./start --once --notify console
```
