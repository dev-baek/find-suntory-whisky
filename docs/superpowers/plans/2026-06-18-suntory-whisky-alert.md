# Suntory Whisky Alert Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local macOS CLI service that monitors configured public sources every 30 minutes and sends notifications for recent Tokyo purchase reports for 白州, 響, and 山崎/山﨑 whisky.

**Architecture:** The app is a small Python package with focused modules for models, matching, storage, source adapters, notifications, and CLI orchestration. Source adapters emit normalized candidate items; a deterministic matcher filters them; SQLite handles deduplication and audit history.

**Tech Stack:** Python 3.11+, pytest, requests, beautifulsoup4, PyYAML, SQLite, macOS osascript notifications, POSIX shell `./start`.

---

## File Structure

- Create: `pyproject.toml` for package metadata and pytest config.
- Create: `requirements.txt` for runtime and test dependencies.
- Create: `start` for one-command local execution.
- Create: `config/sources.yml` for configurable public sources.
- Create: `src/whisky_alerts/__init__.py` for package marker.
- Create: `src/whisky_alerts/__main__.py` for `python -m whisky_alerts`.
- Create: `src/whisky_alerts/models.py` for shared dataclasses.
- Create: `src/whisky_alerts/matcher.py` for deterministic filtering and summaries.
- Create: `src/whisky_alerts/storage.py` for SQLite schema and deduplication.
- Create: `src/whisky_alerts/notifier.py` for macOS and console notification transports.
- Create: `src/whisky_alerts/sources.py` for configured static/search/RSS source adapters.
- Create: `src/whisky_alerts/runner.py` for crawl loop orchestration.
- Create: `tests/test_matcher.py` for matcher behavior.
- Create: `tests/test_storage.py` for SQLite behavior.
- Create: `tests/test_sources.py` for source parsing behavior.
- Create: `tests/test_runner.py` for orchestration behavior.

### Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `start`
- Create: `config/sources.yml`
- Create: `src/whisky_alerts/__init__.py`
- Create: `src/whisky_alerts/__main__.py`
- Create: `src/whisky_alerts/models.py`

- [ ] **Step 1: Write smoke test for package import**

Create `tests/test_package.py`:

```python
def test_package_imports():
    import whisky_alerts

    assert whisky_alerts.__version__ == "0.1.0"
```

- [ ] **Step 2: Run smoke test to verify it fails**

Run: `PYTHONPATH=src python3 -m pytest tests/test_package.py -q`

Expected: FAIL with `ModuleNotFoundError` because the package does not exist yet.

- [ ] **Step 3: Create minimal package scaffold**

Create `pyproject.toml`, `requirements.txt`, `start`, `config/sources.yml`, `src/whisky_alerts/__init__.py`, `src/whisky_alerts/__main__.py`, and `src/whisky_alerts/models.py`.

- [ ] **Step 4: Run smoke test to verify it passes**

Run: `PYTHONPATH=src python3 -m pytest tests/test_package.py -q`

Expected: PASS.

### Task 2: Matcher

**Files:**
- Create: `src/whisky_alerts/matcher.py`
- Test: `tests/test_matcher.py`

- [ ] **Step 1: Write failing matcher tests**

Create `tests/test_matcher.py` with tests for 48-hour filtering, product/purchase/location matching, negative intent rejection, and summary creation.

- [ ] **Step 2: Run matcher tests to verify they fail**

Run: `PYTHONPATH=src python3 -m pytest tests/test_matcher.py -q`

Expected: FAIL because `whisky_alerts.matcher` does not exist.

- [ ] **Step 3: Implement matcher**

Create `src/whisky_alerts/matcher.py` with `evaluate_candidate` and `summarize_text`.

- [ ] **Step 4: Run matcher tests to verify they pass**

Run: `PYTHONPATH=src python3 -m pytest tests/test_matcher.py -q`

Expected: PASS.

### Task 3: Storage

**Files:**
- Create: `src/whisky_alerts/storage.py`
- Test: `tests/test_storage.py`

- [ ] **Step 1: Write failing storage tests**

Create `tests/test_storage.py` with tests for schema creation, URL deduplication, alert recording, and run recording.

- [ ] **Step 2: Run storage tests to verify they fail**

Run: `PYTHONPATH=src python3 -m pytest tests/test_storage.py -q`

Expected: FAIL because `whisky_alerts.storage` does not exist.

- [ ] **Step 3: Implement SQLite repository**

Create `src/whisky_alerts/storage.py` with `Repository`.

- [ ] **Step 4: Run storage tests to verify they pass**

Run: `PYTHONPATH=src python3 -m pytest tests/test_storage.py -q`

Expected: PASS.

### Task 4: Source Adapters

**Files:**
- Create: `src/whisky_alerts/sources.py`
- Test: `tests/test_sources.py`

- [ ] **Step 1: Write failing source tests**

Create `tests/test_sources.py` with tests for static HTML parsing, RSS parsing, URL normalization, and source config loading.

- [ ] **Step 2: Run source tests to verify they fail**

Run: `PYTHONPATH=src python3 -m pytest tests/test_sources.py -q`

Expected: FAIL because `whisky_alerts.sources` does not exist.

- [ ] **Step 3: Implement source adapters**

Create `src/whisky_alerts/sources.py` with config loading and fetch/parser functions.

- [ ] **Step 4: Run source tests to verify they pass**

Run: `PYTHONPATH=src python3 -m pytest tests/test_sources.py -q`

Expected: PASS.

### Task 5: Notifier

**Files:**
- Create: `src/whisky_alerts/notifier.py`
- Test: `tests/test_notifier.py`

- [ ] **Step 1: Write failing notifier tests**

Create `tests/test_notifier.py` with tests that console notifier prints URL and macOS notifier builds a safe osascript command without running it.

- [ ] **Step 2: Run notifier tests to verify they fail**

Run: `PYTHONPATH=src python3 -m pytest tests/test_notifier.py -q`

Expected: FAIL because `whisky_alerts.notifier` does not exist.

- [ ] **Step 3: Implement notifiers**

Create `src/whisky_alerts/notifier.py` with `ConsoleNotifier` and `MacOSNotifier`.

- [ ] **Step 4: Run notifier tests to verify they pass**

Run: `PYTHONPATH=src python3 -m pytest tests/test_notifier.py -q`

Expected: PASS.

### Task 6: Runner and CLI

**Files:**
- Create: `src/whisky_alerts/runner.py`
- Modify: `src/whisky_alerts/__main__.py`
- Test: `tests/test_runner.py`

- [ ] **Step 1: Write failing runner tests**

Create `tests/test_runner.py` with tests that one-shot mode evaluates candidates, skips duplicates, records alerts, and does not stop when one source fails.

- [ ] **Step 2: Run runner tests to verify they fail**

Run: `PYTHONPATH=src python3 -m pytest tests/test_runner.py -q`

Expected: FAIL because `whisky_alerts.runner` does not exist.

- [ ] **Step 3: Implement runner and CLI**

Create `src/whisky_alerts/runner.py` and update `src/whisky_alerts/__main__.py`.

- [ ] **Step 4: Run runner tests to verify they pass**

Run: `PYTHONPATH=src python3 -m pytest tests/test_runner.py -q`

Expected: PASS.

### Task 7: Final Verification

**Files:**
- Modify as needed based on verification output.

- [ ] **Step 1: Run full test suite**

Run: `PYTHONPATH=src python3 -m pytest -q`

Expected: all tests pass.

- [ ] **Step 2: Run one-shot CLI against fixture config**

Run: `PYTHONPATH=src python3 -m whisky_alerts --once --notify console`

Expected: command exits without crashing and prints a run summary.

- [ ] **Step 3: Check git status**

Run: `git status --short`

Expected: only intended project files are modified or added.

