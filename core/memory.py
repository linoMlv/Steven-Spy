from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from config.settings import PROJECT_ROOT, get_settings


@dataclass
class MemoryHit:
    id: str
    distance: float
    metadata: dict


class SemanticMemory:
    """Wrapper ChromaDB — dédoublonnage sémantique et stockage des événements."""

    def __init__(self) -> None:
        import chromadb
        from chromadb.utils import embedding_functions

        s = get_settings().memory
        persist = PROJECT_ROOT / s.persist_dir
        persist.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(persist))
        # Modèle multilingue (FR + EN + 50 autres) plutôt que le défaut
        # all-MiniLM-L6-v2 anglophone — la veille est typiquement FR.
        ef = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=s.embedding_model
        )
        self._collection = self._client.get_or_create_collection(
            name=s.collection,
            metadata={"hnsw:space": "cosine"},
            embedding_function=ef,
        )
        self._threshold = s.dedup_threshold

    @staticmethod
    def hash_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def is_duplicate(self, text: str) -> bool:
        if self._collection.count() == 0:
            return False
        res = self._collection.query(query_texts=[text], n_results=1)
        distances = res.get("distances", [[]])[0]
        if not distances:
            return False
        similarity = 1.0 - float(distances[0])
        return similarity >= self._threshold

    def store(self, text: str, metadata: dict) -> str:
        item_id = self.hash_text(text + str(metadata.get("url", "")))
        self._collection.add(ids=[item_id], documents=[text], metadatas=[metadata])
        return item_id

    def count(self) -> int:
        return self._collection.count()
