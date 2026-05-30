import uuid
from typing import List, Dict, Any, Optional
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sentence_transformers import SentenceTransformer, CrossEncoder

from app.config import settings

class VectorStoreService:
    def __init__(self):
        self._client: Optional[QdrantClient] = None
        self._encoder: Optional[SentenceTransformer] = None
        self._reranker: Optional[CrossEncoder] = None

    @property
    def client(self) -> QdrantClient:
        if self._client is None:
            # Initialize Qdrant Client (pointing to disk storage for persistence)
            self._client = QdrantClient(path=settings.QDRANT_PATH)
            self._ensure_collection_exists()
        return self._client

    @property
    def encoder(self) -> SentenceTransformer:
        if self._encoder is None:
            self._encoder = SentenceTransformer(settings.EMBEDDING_MODEL)
        return self._encoder

    @property
    def reranker(self) -> CrossEncoder:
        if self._reranker is None:
            self._reranker = CrossEncoder(settings.RERANK_MODEL)
        return self._reranker

    def _ensure_collection_exists(self) -> None:
        """Create the Qdrant collection if it does not already exist."""
        collections = self._client.get_collections().collections
        exists = any(c.name == settings.QDRANT_COLLECTION for c in collections)
        
        if not exists:
            # all-MiniLM-L6-v2 embedding dimension is 384
            self._client.create_collection(
                collection_name=settings.QDRANT_COLLECTION,
                vectors_config=qmodels.VectorParams(
                    size=384, 
                    distance=qmodels.Distance.COSINE
                )
            )

    def index_document(self, document_id: str, chunks: List[str], metadata: Dict[str, Any]) -> None:
        """Generate embeddings and index chunks into Qdrant."""
        if not chunks:
            return

        # Generate embeddings in batch for performance
        embeddings = self.encoder.encode(chunks, show_progress_bar=False)

        points = []
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            points.append(
                qmodels.PointStruct(
                    id=str(uuid.uuid4()),
                    vector=embedding.tolist(),
                    payload={
                        "document_id": document_id,
                        "chunk_text": chunk,
                        "chunk_index": i,
                        "title": metadata.get("title"),
                        "company_name": metadata.get("company_name"),
                        "document_type": metadata.get("document_type"),
                        "uploaded_by": metadata.get("uploaded_by"),
                    }
                )
            )

        self.client.upsert(
            collection_name=settings.QDRANT_COLLECTION,
            points=points
        )

    def delete_document(self, document_id: str) -> None:
        """Remove document chunks from the vector database."""
        self.client.delete(
            collection_name=settings.QDRANT_COLLECTION,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="document_id",
                            match=qmodels.MatchValue(value=document_id)
                        )
                    ]
                )
            )
        )

    def search(self, query: str, company_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Perform vector search followed by CrossEncoder reranking.
        Retrieves top_k_retrieval (20), reranks, and returns top_k_rerank (5).
        """
        # 1. Generate query embedding
        query_vector = self.encoder.encode(query).tolist()

        # 2. Build filters (scope query to specific company if client role is active)
        filter_cond = None
        if company_name:
            filter_cond = qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="company_name",
                        match=qmodels.MatchValue(value=company_name)
                    )
                ]
            )

        # 3. Perform Qdrant vector search
        search_results = self.client._client.search(
            collection_name=settings.QDRANT_COLLECTION,
            query_vector=query_vector,
            query_filter=filter_cond,
            limit=settings.TOP_K_RETRIEVAL
        )

        if not search_results:
            return []

        # 4. Rerank top results with CrossEncoder
        # Prepare pairs: (query, document_chunk_text)
        pairs = [[query, res.payload["chunk_text"]] for res in search_results]
        rerank_scores = self.reranker.predict(pairs)

        # 5. Sort by reranker score
        ranked_results = []
        for res, score in zip(search_results, rerank_scores):
            ranked_results.append({
                "document_id": res.payload["document_id"],
                "title": res.payload["title"],
                "company_name": res.payload["company_name"],
                "document_type": res.payload["document_type"],
                "chunk_text": res.payload["chunk_text"],
                "score": float(score)  # Convert numpy float to native Python float
            })

        # Sort descending by cross-encoder score
        ranked_results.sort(key=lambda x: x["score"], reverse=True)

        # Return top_k_rerank (5) results
        return ranked_results[:settings.TOP_K_RERANK]

    def get_context(self, document_id: str, company_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve all stored chunks for a specific document, preserving chunk index order."""
        conditions = [
            qmodels.FieldCondition(
                key="document_id",
                match=qmodels.MatchValue(value=document_id)
            )
        ]
        
        if company_name:
            conditions.append(
                qmodels.FieldCondition(
                    key="company_name",
                    match=qmodels.MatchValue(value=company_name)
                )
            )
            
        scroll_results, _ = self.client.scroll(
            collection_name=settings.QDRANT_COLLECTION,
            scroll_filter=qmodels.Filter(must=conditions),
            limit=1000,
            with_payload=True,
            with_vectors=False
        )

        # Sort chunks by chunk_index to reconstruct document order
        sorted_chunks = sorted(
            [{"text": r.payload["chunk_text"], "index": r.payload.get("chunk_index", 0)} for r in scroll_results],
            key=lambda x: x["index"]
        )

        return sorted_chunks

# Singleton instance
vector_store_service = VectorStoreService()
