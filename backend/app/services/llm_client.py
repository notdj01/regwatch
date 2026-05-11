from openai import AsyncOpenAI, OpenAI

from app.config import settings


def get_llm_client() -> OpenAI:
    return OpenAI(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        timeout=settings.llm_timeout_seconds,
    )


def get_async_llm_client() -> AsyncOpenAI:
    return AsyncOpenAI(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        timeout=settings.llm_timeout_seconds,
    )


def get_llm_model() -> str:
    return settings.llm_model


def create_chat_completion(messages: list[dict[str, str]], temperature: float = 0.2):
    client = get_llm_client()
    return client.chat.completions.create(
        model=get_llm_model(),
        messages=messages,
        temperature=temperature,
    )


async def create_async_chat_completion(messages: list[dict[str, str]], temperature: float = 0.2):
    client = get_async_llm_client()
    return await client.chat.completions.create(
        model=get_llm_model(),
        messages=messages,
        temperature=temperature,
    )
