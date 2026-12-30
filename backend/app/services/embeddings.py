from openai import OpenAI

from app.core.config import settings


class EmbeddingService:
    def __init__(self):
        self._client: OpenAI | None = None

    @property
    def client(self) -> OpenAI:
        if self._client is None:
            self._client = OpenAI(api_key=settings.openai_api_key)
        return self._client

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not settings.openai_api_key:
            # Deterministic fallback for local/dev without API key: tiny hash vectors.
            # Not semantically meaningful, but keeps the pipeline runnable.
            out = []
            for t in texts:
                v = [0.0] * 256
                for i, ch in enumerate(t.encode("utf-8")[:2048]):
                    v[i % 256] += (ch / 255.0)
                norm = sum(x * x for x in v) ** 0.5 or 1.0
                out.append([x / norm for x in v])
            return out
        resp = self.client.embeddings.create(model=settings.embedding_model, input=texts)
        return [d.embedding for d in resp.data]


embeddings = EmbeddingService()
