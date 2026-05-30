import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "Financial Document Management API"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "super_secret_financial_key_change_me_in_production")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    
    # Storage Paths
    DATABASE_URL: str = "sqlite:///./storage/financial_app.db"
    UPLOAD_DIR: str = "./storage/documents"
    QDRANT_PATH: str = "./storage/qdrant"
    QDRANT_COLLECTION: str = "financial_docs"
    
    # Model Configurations
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    RERANK_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    
    # Vector search settings
    TOP_K_RETRIEVAL: int = 20
    TOP_K_RERANK: int = 5
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50

    class Config:
        case_sensitive = True

settings = Settings()

# Ensure storage directories exist
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(settings.QDRANT_PATH, exist_ok=True)
os.makedirs("./storage", exist_ok=True)
