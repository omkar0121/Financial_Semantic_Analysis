from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional
from datetime import datetime

# Token Schemas
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None
    roles: List[str] = []

# Role Schemas
class RoleBase(BaseModel):
    name: str = Field(..., example="Financial Analyst")
    description: Optional[str] = Field(None, example="Can upload and edit documents")

class RoleCreate(RoleBase):
    pass

class RoleResponse(RoleBase):
    id: int

    class Config:
        from_attributes = True

class UserAssignRole(BaseModel):
    user_id: int
    role_name: str

# User Schemas
class UserBase(BaseModel):
    email: EmailStr
    company: Optional[str] = Field(None, example="Acme Corp")

class UserCreate(UserBase):
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(UserBase):
    id: int
    is_active: bool
    created_at: datetime
    roles: List[RoleResponse] = []

    class Config:
        from_attributes = True

# Document Schemas
class DocumentBase(BaseModel):
    title: str
    company_name: str
    document_type: str = Field(..., description="Type of document (e.g., invoice, report, contract)")

class DocumentCreate(DocumentBase):
    pass

class DocumentResponse(BaseModel):
    document_id: str = Field(..., alias="id")
    title: str
    company_name: str
    document_type: str
    uploaded_by: Optional[str] = None  # We will return the email of the uploader
    created_at: datetime

    class Config:
        from_attributes = True
        populate_by_name = True

# RAG Schemas
class RAGSearchQuery(BaseModel):
    query: str = Field(..., example="financial risk related to high debt ratio")

class RAGChunkResponse(BaseModel):
    document_id: str
    title: str
    company_name: str
    document_type: str
    chunk_text: str
    score: float

class RAGSearchResponse(BaseModel):
    query: str
    results: List[RAGChunkResponse]

class RAGContextResponse(BaseModel):
    document_id: str
    title: str
    company_name: str
    chunks: List[str]
