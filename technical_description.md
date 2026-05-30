# Technical Documentation: Financial Document Management with Semantic Analysis

This document describes the design patterns, security enforcement, database relationships, and retriever-reranker pipeline for the system.

---

## System Architecture Overview

The system is a modular FastAPI application built with a separate database schema layer, service layer, and router layer. 

```
                                    ┌───────────────────────┐
                                    │      Client App /     │
                                    │    Verification CLI   │
                                    └───────────┬───────────┘
                                                │ REST HTTP (JWT)
                                                ▼
                                    ┌───────────────────────┐
                                    │      FastAPI Router   │
                                    └───────────┬───────────┘
                                                │ Checks RBAC
                                                ▼
                                    ┌───────────────────────┐
                     ┌─────────────►│   Services / Logic    │◄─────────────┐
                     │              └───────────┬───────────┘              │
                     │                          │                          │
                     ▼                          ▼                          ▼
        ┌─────────────────────────┐┌─────────────────────────┐┌─────────────────────────┐
        │    Relational DB        ││    File System          ││     Vector DB           │
        │    (SQLAlchemy/SQLite)  ││    (Upload Storage)     ││     (Qdrant Local)      │
        └─────────────────────────┘└─────────────────────────┘└─────────────────────────┘
```

1. Relational Database: Keeps track of structured users, roles, relationships, and document metadata.
2. File System: Stores raw binary files (.pdf, .txt) using uuid-prefixed filenames in a local storage folder.
3. Vector Database: Indexes text segments and their semantic representations for retrieval.
4. Machine Learning Pipeline: Uses sentence embedding models and cross-encoders running locally to ensure data privacy and run offline.

---

## Codebase File Structure and File Responsibilities

### Root Directory
- requirements.txt: Lists all application libraries, including fastapi, uvicorn, sqlalchemy, qdrant-client, sentence-transformers, pypdf, and langchain components.
- verify_system.py: An E2E testing framework. It sets up users and roles, uploads PDFs and TXTs, generates indexes, performs cross-company isolation checks, tests semantic queries, validates cross-encoder ranking, checks auditor boundaries, and deletes indexes.
- run_project.bat: A Windows batch file. It cleans running ports, creates .venv, updates pip, installs requirements, boots the uvicorn server, waits for weight initialization, runs E2E tests, and shuts down uvicorn when done.
- technical_description.md: This architectural and code guide.

### Application Module (app/)

#### 1. Configuration and Storage
- app/config.py: Manages paths, collection names, model parameters, chunk sizing, and access token settings. Creates folder trees (./storage/documents, ./storage/qdrant) on initialization.
- app/database.py: Establishes the SQLAlchemy engine and connection sessions. Implements the get_db generator which automatically releases sqlite locks at the end of every request cycle.

#### 2. Models and Schemas
- app/models.py: Establishes database entities using SQLAlchemy. Sets up User-Role many-to-many relationship mapping and Document-User foreign keys.
- app/schemas.py: Manages Pydantic validation structures, enforcing correct data types for registering, logging in, role mapping, document uploading, and RAG requests.

#### 3. Security and Access Control
- app/security.py: Exposes direct-bcrypt hashing functions (get_password_hash, verify_password) and JWT encoding/decoding. Includes the RoleChecker dependency injection class which enforces RBAC limits.

#### 4. Business Logic Services (app/services/)
- app/services/doc_processor.py: Houses the text extraction engine. Parses PDF streams using PdfReader and splits the text into chunks using LangChain's RecursiveCharacterTextSplitter.
- app/services/vector_store.py: Houses the core semantic RAG engine. Lazily loads ML weights to optimize start time. Indexes chunks into Qdrant, searches matching vectors, and executes Cross-Encoder reranking.

#### 5. API Router Controllers (app/routers/)
- app/routers/auth.py: Handles /auth/register and /auth/login token generation.
- app/routers/roles.py: Handles roles administration (/roles/create, /users/assign-role, /users/{id}/roles, /users/{id}/permissions).
- app/routers/documents.py: Manages document lifecycle (/documents/upload, GET /documents, GET /documents/{id}, DELETE /documents/{id}, GET /documents/search).
- app/routers/rag.py: Manages cognitive processing pipelines (/rag/index-document, /rag/remove-document/{id}, /rag/search, /rag/context/{id}).

---

## Security and Tenant Scoping (RBAC and Company Boundary)

The security system runs on two layers:
1. RBAC Guard: Blocks unauthorized requests using the RoleChecker class:
   - Admin: Full permissions.
   - Financial Analyst: Upload and write documents, trigger RAG indexing.
   - Auditor: Review documents and run searches.
   - Client: Read-only actions.
2. Company Tenant Isolation: If the user has ONLY the Client role, they are restricted to their company's documents. The application filters records using company_name:
   - SQL Metadata Listings: Lists and metadata searches return empty lists or filter records where Document.company_name == User.company.
   - Vector Query Scoping: Applies a Qdrant filter condition matching the payload's company_name directly to the client's company before executing vector similarity searches.

---

## The RAG Retrieval Pipeline

The retrieval pipeline uses a two-stage approach (Vector Retrieval and Cross-Encoder Reranking):

```
User Query (e.g. "financial risk of high debt")
  │
  ▼
Embedding Generator (sentence-transformers/all-MiniLM-L6-v2)
  │ (Encodes query into a 384-dimensional floating point vector)
  ▼
Vector search on Qdrant local index (with company scoping filter applied for clients)
  │
  ▼ Retrieve Top 20 Candidates (Cosine Similarity)
  │
  ▼
Cross-Encoder Reranker (cross-encoder/ms-marco-MiniLM-L-6-v2)
  │ (Scores [query, chunk] text pairs to evaluate deep relevance)
  ▼
Sort results by cross-encoder score descending
  │
  ▼ Filter top 5
Return Top 5 Most Relevant Results
```

### 1. Vector Search (Stage 1)
First, the user's query is converted to a vector using the 384-dimensional all-MiniLM-L6-v2 model. Qdrant performs a Cosine similarity search against the indexed document chunks. This step finds the top 20 candidate chunks.

### 2. Reranking (Stage 2)
Cosine similarity on embeddings matches global keyword overlap but sometimes misses semantic context. To address this, we pass the top 20 candidates through ms-marco-MiniLM-L-6-v2 (a Cross-Encoder model). The CrossEncoder processes the query and each chunk text together, outputting a relevance score. The chunks are sorted by this score, and the top 5 are returned.
