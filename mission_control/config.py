"""Choose a free LLM provider via environment variables.

All providers below expose an OpenAI-compatible chat API, so one client works for all of them.
Free-tier limits and model names change over time: if a model is rejected, set LLM_MODEL in .env
to a current one from the provider's model list.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    key_env: str | None  
    default_model: str
    signup_url: str


PROVIDERS = {
    "groq": Provider(
        "groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b", "https://console.groq.com/keys"
    ),
    "gemini": Provider(
        "gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY", "gemini-2.5-flash", "https://aistudio.google.com/apikey"
    ),
    "openrouter": Provider(
        "openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "meta-llama/llama-3.3-70b-instruct:free", "https://openrouter.ai/keys"
    ),
    "ollama": Provider("ollama", "http://localhost:11434/v1", None, "llama3.1", "https://ollama.com/download"),
}

@dataclass(frozen=True)
class LLMConfig:
    provider: str
    base_url: str
    api_key: str
    model: str


def load_llm_config(env=None) -> LLMConfig:
    env = os.environ if env is None else env
    name = env.get("LLM_PROVIDER", "groq").strip().lower()
    if name not in PROVIDERS:
        raise ConfigError(f"Unknown LLM_PROVIDER '{name}'. Choose one of: {', '.join(PROVIDERS)}.")
    p = PROVIDERS[name]

    if p.key_env is None:
        api_key = "not-needed"  
    else:
        api_key = env.get(p.key_env, "").strip()
        if not api_key or api_key.startswith("your-"):
            raise ConfigError(f"{p.key_env} is not set. Get a free key at {p.signup_url} and put it in your .env file.")

    model = env.get("LLM_MODEL", "").strip() or p.default_model
    return LLMConfig(name, p.base_url, api_key, model)
