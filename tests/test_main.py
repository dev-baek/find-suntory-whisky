import os

from whisky_alerts.__main__ import _load_dotenv


def test_load_dotenv_sets_missing_environment_values(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text(
        """
# local secrets
OPENAI_API_KEY="test-key"
OPENAI_MODEL=from-file
EMPTY_VALUE=
""",
        encoding="utf-8",
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_MODEL", "already-set")

    _load_dotenv(env_path)

    assert os.environ["OPENAI_API_KEY"] == "test-key"
    assert os.environ["OPENAI_MODEL"] == "already-set"
    assert "EMPTY_VALUE" not in os.environ
