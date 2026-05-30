from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database import get_db
from app.models import User, Document
from app.schemas import RAGSearchQuery, RAGSearchResponse, RAGChunkResponse, RAGContextResponse
from app.security import RoleChecker, get_current_user
from app.services.doc_processor import DocumentProcessor
from app.services.vector_store import vector_store_service

router = APIRouter(prefix="/rag", tags=["RAG & Semantic Search"])

analyst_or_admin = RoleChecker(allowed_roles=["Financial Analyst", "Admin"])
all_authenticated = get_current_user

class IndexRequest(BaseModel):
    document_id: str = Field(..., example="550e8400-e29b-41d4-a716-446655440000")

@router.post("/index-document", status_code=status.HTTP_200_OK)
def index_document(
    request: IndexRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(analyst_or_admin)
):
    # Find document in SQLite database
    doc = db.query(Document).filter(Document.id == request.document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document with ID {request.document_id} not found."
        )

    # 1. Text Extraction
    try:
        raw_text = DocumentProcessor.extract_text(doc.file_path)
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found at path: {doc.file_path}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to extract text: {str(e)}"
        )

    if not raw_text.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The document is empty or text could not be extracted."
        )

    # 2. Chunking
    chunks = DocumentProcessor.chunk_text(raw_text)
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Document text was split into 0 chunks."
        )

    # 3. Embedding & Vector Database Indexing
    try:
        uploader_email = doc.uploader.email if doc.uploader else "Unknown"
        metadata = {
            "title": doc.title,
            "company_name": doc.company_name,
            "document_type": doc.document_type,
            "uploaded_by": uploader_email
        }
        vector_store_service.index_document(doc.id, chunks, metadata)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Vector DB indexing failed: {str(e)}"
        )

    return {
        "message": f"Successfully processed and indexed document '{doc.title}'",
        "document_id": doc.id,
        "chunks_created": len(chunks)
    }

@router.delete("/remove-document/{id}", status_code=status.HTTP_200_OK)
def remove_document_embeddings(
    id: str,
    current_user: User = Depends(analyst_or_admin)
):
    try:
        vector_store_service.delete_document(id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to remove document embeddings: {str(e)}"
        )
    return {"message": f"Embeddings for document {id} have been removed from the vector database."}

@router.post("/search", response_model=RAGSearchResponse)
def semantic_search(
    query_in: RAGSearchQuery,
    current_user: User = Depends(all_authenticated)
):
    user_roles = [r.name for r in current_user.roles]
    
    # Restrict Client role to search only their company's documents
    company_filter = None
    if "Admin" not in user_roles and "Financial Analyst" not in user_roles and "Auditor" not in user_roles:
        if "Client" in user_roles:
            company_filter = current_user.company
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: No role assigned."
            )

    try:
        results = vector_store_service.search(query_in.query, company_name=company_filter)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Semantic search query failed: {str(e)}"
        )

    chunk_responses = [
        RAGChunkResponse(
            document_id=res["document_id"],
            title=res["title"],
            company_name=res["company_name"],
            document_type=res["document_type"],
            chunk_text=res["chunk_text"],
            score=res["score"]
        ) for res in results
    ]

    return RAGSearchResponse(
        query=query_in.query,
        results=chunk_responses
    )

@router.get("/context/{document_id}", response_model=RAGContextResponse)
def get_document_context(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(all_authenticated)
):
    # Verify document exists in relational database first
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document with ID {document_id} not found."
        )

    user_roles = [r.name for r in current_user.roles]
    company_filter = None
    
    # Restrict Client role
    if "Admin" not in user_roles and "Financial Analyst" not in user_roles and "Auditor" not in user_roles:
        if "Client" in user_roles:
            if doc.company_name != current_user.company:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not authorized to access this document's context."
                )
            company_filter = current_user.company
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied."
            )

    try:
        chunks_data = vector_store_service.get_context(document_id, company_name=company_filter)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch document context: {str(e)}"
        )

    # Return reconstructed list of chunk texts
    return RAGContextResponse(
        document_id=document_id,
        title=doc.title,
        company_name=doc.company_name,
        chunks=[chunk["text"] for chunk in chunks_data]
    )
