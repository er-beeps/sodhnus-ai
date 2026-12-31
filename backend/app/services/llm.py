from collections.abc import AsyncGenerator

from openai import AsyncOpenAI

from app.core.config import settings


class LLMService:
    def __init__(self):
        self._client: AsyncOpenAI | None = None

    @property
    def client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = AsyncOpenAI(base_url=settings.openrouter_api_url, api_key=settings.openrouter_api_key)
        return self._client

    async def stream(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        if not settings.openrouter_api_key:
            yield "LLM is not configured. Set OPENROUTER_API_KEY in your .env to enable answers."
            return
        stream = await self.client.chat.completions.create(
            model=settings.chat_model,
            messages=messages,
            stream=True,
            temperature=0.5,
        )
        async for event in stream:
            delta = event.choices[0].delta.content if event.choices else None
            if delta:
                yield delta


llm = LLMService()
