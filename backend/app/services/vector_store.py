from uuid import uuid4

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.core.config import settings


class VectorStore:
    def __init__(self):
        self._client: QdrantClient | None = None

    @property
    def client(self) -> QdrantClient:
        if self._client is None:
            self._client = QdrantClient(url=settings.qdrant_url)
        return self._client

    def ensure_collection(self, vector_size: int) -> None:
        collections = [c.name for c in self.client.get_collections().collections]
        if settings.qdrant_collection not in collections:
            self.client.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config=qm.VectorParams(size=vector_size, distance=qm.Distance.COSINE),
            )

    def upsert_chunks(self, *, vectors: list[list[float]], payloads: list[dict]) -> None:
        if not vectors:
            return
        self.ensure_collection(len(vectors[0]))
        points = [
            qm.PointStruct(id=str(uuid4()), vector=vec, payload=payload)
            for vec, payload in zip(vectors, payloads)
        ]
        self.client.upsert(collection_name=settings.qdrant_collection, points=points)

    def search(self, *, query_vector: list[float], document_ids: list[str], limit: int = 8) -> list[dict]:
        try:
            self.ensure_collection(len(query_vector))
        except Exception:
            return []
        flt = qm.Filter(
            must=[qm.FieldCondition(key="document_id", match=qm.MatchAny(any=document_ids))]
        )
        try:
            results = self.client.search(
                collection_name=settings.qdrant_collection,
                query_vector=query_vector,
                query_filter=flt,
                limit=limit,
                with_payload=True,
            )
        except Exception:
            return []
        out = []
        for r in results:
            payload = dict(r.payload or {})
            payload["score"] = r.score
            out.append(payload)
        return out

    def delete_by_document(self, document_id: str) -> None:
        try:
            self.client.delete(
                collection_name=settings.qdrant_collection,
                points_selector=qm.FilterSelector(
                    filter=qm.Filter(must=[qm.FieldCondition(key="document_id", match=qm.MatchValue(value=document_id))])
                ),
            )
        except Exception:
            pass


vector_store = VectorStore()
