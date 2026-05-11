import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = os.getenv("REGWATCH_LLM_BASE_URL", "http://localhost:8001/v1")
    llm_api_key: str = os.getenv("REGWATCH_LLM_API_KEY", "local-dev-key")
    llm_model: str = os.getenv("REGWATCH_LLM_MODEL", "mistralai/Mistral-7B-Instruct-v0.3")
    llm_timeout_seconds: float = float(os.getenv("REGWATCH_LLM_TIMEOUT_SECONDS", "30"))
    fetch_timeout_seconds: float = float(os.getenv("REGWATCH_FETCH_TIMEOUT_SECONDS", "10"))
    fetch_retry_timeout_seconds: float = float(os.getenv("REGWATCH_FETCH_RETRY_TIMEOUT_SECONDS", "15"))
    fetch_user_agent: str = os.getenv("REGWATCH_FETCH_USER_AGENT", "RegWatch/0.1 compliance research bot")


settings = Settings()
