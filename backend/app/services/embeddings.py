from openai import OpenAI

from app.core.config import settings


class EmbeddingService:
    def __init__(self):
        self._client: OpenAI | None = None
        self._hf_model = None

    @property
    def client(self) -> OpenAI:
        if self._client is None:
            api_key = settings.embedding_api_key or settings.openrouter_api_key or settings.openai_api_key
            base_url = settings.embedding_api_url or settings.openrouter_api_url or None
            self._client = OpenAI(base_url=base_url, api_key=api_key or "not-needed")
        return self._client

    def _embed_openai_compatible(self, texts: list[str], batch_size: int) -> list[list[float]]:
        results: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start:start + batch_size]
            response = self.client.embeddings.create(model=settings.embedding_model, input=batch)
            ordered = sorted(response.data, key=lambda item: item.index)
            results.extend(item.embedding for item in ordered)
        return results

    def _embed_huggingface(self, texts: list[str], batch_size: int) -> list[list[float]]:
        try:
            from sentence_transformers import SentenceTransformer
        except Exception as e:
            raise RuntimeError(
                "HuggingFace embeddings require `sentence-transformers` (and torch). "
                "Install it or use embedding_provider='openai_compatible'."
            ) from e
        if self._hf_model is None:
            self._hf_model = SentenceTransformer(settings.embedding_model)
        vectors = self._hf_model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [v.tolist() for v in vectors]

    def embed_texts(self, texts: list[str], batch_size: int = 100) -> list[list[float]]:
        if not texts:
            return []
        provider = (settings.embedding_provider or "openai_compatible").lower()
        if provider == "huggingface":
            return self._embed_huggingface(texts, batch_size)
        return self._embed_openai_compatible(texts, batch_size)


embeddings = EmbeddingService()
