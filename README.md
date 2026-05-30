# Financial Document Management with Semantic Analysis

A high-performance FastAPI application for enterprise financial document management, featuring Role-Based Access Control (RBAC), automatic text extraction, semantic search chunking, local Sentence-Transformers embeddings, Qdrant vector database, and Cross-Encoder reranking.

## Key Features

- **Robust REST API**: Endpoints for authentication, user role management, document uploading, and full metadata-based query search.
- **Role-Based Access Control (RBAC)**: Fine-grained permissions for four primary roles: `Admin`, `Financial Analyst`, `Auditor`, and `Client`.
- **Client Document Isolation**: Client queries, lists, and search contexts are cryptographically scoped and filtered to match their own company name.
- **RAG Pipeline**:
  - **Extraction**: Automated PDF and TXT text extraction.
  - **Chunking**: LangChain `RecursiveCharacterTextSplitter` splitting documents into semantic 500-character segments.
  - **Embeddings**: SentenceTransformers `all-MiniLM-L6-v2` generating 384-dimensional vector embeddings locally (offline).
  - **Vector Database**: File-backed local Qdrant engine persisting chunks.
  - **Reranker**: CrossEncoder `ms-marco-MiniLM-L-6-v2` reranking the top 20 candidate vector search results to output the top 5 most relevant insights.

---

## Role-Based Access Control (RBAC) Matrix

| Endpoint | Allowed Roles | Description | Client Isolation |
| :--- | :--- | :--- | :--- |
| `POST /auth/register` | Public | Register a new user | N/A |
| `POST /auth/login` | Public | Obtain a JWT access token | N/A |
| `POST /roles/create` | `Admin` | Register new user roles | N/A |
| `POST /users/assign-role` | `Admin` | Map a role to a user | N/A |
| `GET /users/{id}/roles` | `Admin` or Owner | View user roles | N/A |
| `GET /users/{id}/permissions`| `Admin` or Owner | View user permissions | N/A |
| `POST /documents/upload` | `Financial Analyst`, `Admin` | Upload a PDF/TXT document | Cannot upload outside user company |
| `GET /documents` | `Admin`, `Analyst`, `Auditor`, `Client` | List all documents | Clients only see their own company |
| `GET /documents/{id}` | `Admin`, `Analyst`, `Auditor`, `Client` | Fetch document details | Clients only see their own company |
| `GET /documents/search` | `Admin`, `Analyst`, `Auditor`, `Client` | Filter documents by metadata | Clients only see their own company |
| `DELETE /documents/{id}` | `Admin` | Delete a document | N/A |
| `POST /rag/index-document` | `Financial Analyst`, `Admin` | Extract, chunk, embed, index | N/A |
| `DELETE /rag/remove-document/{id}`| `Financial Analyst`, `Admin` | Remove embeddings | N/A |
| `POST /rag/search` | `Admin`, `Analyst`, `Auditor`, `Client` | Semantic + Cross-Encoder search | Clients only search own company |
| `GET /rag/context/{id}` | `Admin`, `Analyst`, `Auditor`, `Client` | Reconstruct document chunks | Clients only view own company |

---

## Installation and Setup

### Prerequisites
- Python 3.10+ installed on your system.

### 1. Clone and Initialize Environment
In your workspace terminal, create the virtual environment and activate it:

**Windows PowerShell:**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Running the Server
Start the development server with Uvicorn:
```bash
uvicorn app.main:app --reload
```
The application will run on `http://127.0.0.1:8000`. You can access the interactive API documentation at:
- **Swagger UI**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **ReDoc**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

---

## Verification and Automated Testing

We have built a full integration script `verify_system.py` that validates all security configurations, uploads documents, indexes their embeddings, performs semantic searches, and verifies reranking scores.

### How to Run Verification

1. **Delete old database assets** (to start with a clean test suite):
   ```powershell
   Remove-Item -Path ./storage -Recurse -Force -ErrorAction SilentlyContinue
   ```
2. **Start the server** in one terminal:
   ```powershell
   .venv\Scripts\python -m uvicorn app.main:app
   ```
3. **Run the verification script** in another terminal:
   ```powershell
   .venv\Scripts\python verify_system.py
   ```

The script will log successes for:
- User registrations and credential validation.
- Role creation and RBAC constraints (verifying Auditor cannot upload, Client cannot view details of other companies).
- Document uploads and Qdrant chunk indexes.
- Company-isolated semantic query searches.
- Cross-Encoder reranking output (ensuring the most relevant chunk scores highest).
