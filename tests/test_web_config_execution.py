from unittest.mock import AsyncMock

import pytest

from demo.backend import app as backend_app
from src.config import Config


MODEL_ENV_VARS = (
    "DS_MODEL_NAME",
    "DS_API_KEY",
    "DS_BASE_URL",
    "VLM_MODEL_NAME",
    "VLM_API_KEY",
    "VLM_BASE_URL",
    "EMBEDDING_MODEL_NAME",
    "EMBEDDING_API_KEY",
    "EMBEDDING_BASE_URL",
)


def _web_llm_configs():
    return [
        {
            "model_name": "web-chat-model",
            "api_key": "test-chat-key",
            "base_url": "https://example.com/v1",
        },
        {
            "model_name": "web-embedding-model",
            "api_key": "test-embedding-key",
            "base_url": "https://example.com/v1",
        },
        {
            "model_name": "web-vision-model",
            "api_key": "test-vision-key",
            "base_url": "https://example.com/v1",
        },
    ]


def test_web_llm_config_overrides_default_env_placeholders(tmp_path, monkeypatch):
    for variable in MODEL_ENV_VARS:
        monkeypatch.delenv(variable, raising=False)

    config = Config(
        config_dict={
            "target_name": "AI算力产业链",
            "target_type": "financial_industry",
            "output_dir": str(tmp_path),
            "llm_config_list": _web_llm_configs(),
        }
    )

    assert set(config.llm_dict) == {
        "web-chat-model",
        "web-embedding-model",
        "web-vision-model",
    }
    assert config.config["target_type"] == "financial_industry"


@pytest.mark.asyncio
async def test_early_config_error_resets_execution_state(monkeypatch):
    class BrokenConfig:
        def __init__(self, *args, **kwargs):
            raise ValueError("synthetic config error")

    system_config = backend_app.SystemConfig(
        target_name="AI算力产业链",
        target_type="financial_industry",
        llm_configs=[backend_app.LLMConfig(**item) for item in _web_llm_configs()],
        ds_model_name="web-chat-model",
        vlm_model_name="web-vision-model",
        embedding_model_name="web-embedding-model",
    )
    monkeypatch.setattr(backend_app, "Config", BrokenConfig)
    monkeypatch.setattr(backend_app, "current_config", system_config)
    monkeypatch.setattr(backend_app.manager, "broadcast", AsyncMock())
    backend_app.execution_state.update(
        {
            "is_running": True,
            "agents": [],
            "current_priority": None,
        }
    )

    await backend_app.run_report_generation()

    assert backend_app.execution_state["is_running"] is False
    assert backend_app.execution_state["current_priority"] is None
    backend_app.manager.broadcast.assert_awaited_once()
    assert backend_app.manager.broadcast.await_args.args[0]["type"] == "execution_error"
