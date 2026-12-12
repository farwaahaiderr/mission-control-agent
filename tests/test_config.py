import pytest

from mission_control.config import ConfigError, load_llm_config


def test_default_provider_is_groq_and_needs_key():
    with pytest.raises(ConfigError, match="GROQ_API_KEY"):
        load_llm_config({})
    cfg = load_llm_config({"GROQ_API_KEY": "abc"})
    assert cfg.provider == "groq" and cfg.api_key == "abc" and "groq.com" in cfg.base_url


def test_placeholder_key_is_rejected():
    with pytest.raises(ConfigError):
        load_llm_config({"GROQ_API_KEY": "your-groq-key-here"})


def test_other_providers_and_model_override():
    cfg = load_llm_config({"LLM_PROVIDER": "Gemini", "GEMINI_API_KEY": "k", "LLM_MODEL": "my-model"})
    assert cfg.provider == "gemini" and cfg.model == "my-model"
    assert load_llm_config({"LLM_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "k"}).provider == "openrouter"


def test_ollama_needs_no_key():
    cfg = load_llm_config({"LLM_PROVIDER": "ollama"})
    assert cfg.provider == "ollama" and "localhost" in cfg.base_url


def test_unknown_provider():
    with pytest.raises(ConfigError, match="Unknown"):
        load_llm_config({"LLM_PROVIDER": "nope"})
