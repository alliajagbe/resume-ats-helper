import os

from services.env import load_local_env


def test_load_local_env_reads_values_without_overwriting_existing(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        'ATS_MODEL_API_KEY="file-key"\nATS_MODEL_NAME="openai/gpt-oss-120b:free"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ATS_MODEL_NAME", "already-set")

    load_local_env(env_file)

    assert os.environ["ATS_MODEL_API_KEY"] == "file-key"
    assert os.environ["ATS_MODEL_NAME"] == "already-set"
