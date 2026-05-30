import os
import uuid
import shutil
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database import get_db
from app.models import User, Document, Role
from app.schemas import DocumentResponse
from app.security import RoleChecker, get_current_user, settings
from app.services.vector_store import vector_store_service

router = APIRouter(prefix="/documents", tags=["Documents"])

# Checkers for RBAC
analyst_or_admin = RoleChecker(allowed_roles=["Financial Analyst", "Admin"])
admin_only = RoleChecker(allowed_roles=["Admin"])
all_authenticated = get_current_user

@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    title: str = Form(...),
    company_name: str = Form(...),
    document_type: str = Form(..., description="invoice, report, contract"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(analyst_or_admin)
):
    # Validate file extension
    _, ext = os.path.splitext(file.filename.lower())
    if ext not in [".pdf", ".txt"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Only PDF and TXT are allowed."
        )

    # If the user is a Client, verify they are uploading for their own company
    user_roles = [r.name for r in current_user.roles]
    if "Admin" not in user_roles and "Financial Analyst" not in user_roles:
        if current_user.company and company_name != current_user.company:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only upload documents for your own company."
            )

    # Save file to storage
    file_id = str(uuid.uuid4())
    safe_filename = f"{file_id}_{os.path.basename(file.filename)}"
    file_path = os.path.join(settings.UPLOAD_DIR, safe_filename)
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not save file: {str(e)}"
        )

    # Save to database
    db_document = Document(
        id=file_id,
        title=title,
        company_name=company_name,
        document_type=document_type,
        file_path=file_path,
        uploaded_by=current_user.id
    )
    
    db.add(db_document)
    db.commit()
    db.refresh(db_document)
    
    # Map to schema output
    return DocumentResponse(
        id=db_document.id,
        title=db_document.title,
        company_name=db_document.company_name,
        document_type=db_document.document_type,
        uploaded_by=current_user.email,
        created_at=db_document.created_at
    )

@router.get("", response_model=List[DocumentResponse])
def get_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(all_authenticated)
):
    user_roles = [r.name for r in current_user.roles]
    
    query = db.query(Document)
    
    # If the user is a Client, restrict to their company
    if "Admin" not in user_roles and "Financial Analyst" not in user_roles and "Auditor" not in user_roles:
        if "Client" in user_roles:
            query = query.filter(Document.company_name == current_user.company)
        else:
            # No roles defined yet
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: No role assigned."
            )
            
    documents = query.all()
    
    response = []
    for doc in documents:
        uploader_email = doc.uploader.email if doc.uploader else "Unknown"
        response.append(DocumentResponse(
            id=doc.id,
            title=doc.title,
            company_name=doc.company_name,
            document_type=doc.document_type,
            uploaded_by=uploader_email,
            created_at=doc.created_at
        ))
        
    return response

@router.get("/search", response_model=List[DocumentResponse])
def search_documents_metadata(
    title: Optional[str] = None,
    company_name: Optional[str] = None,
    document_type: Optional[str] = None,
    uploaded_by: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(all_authenticated)
):
    user_roles = [r.name for r in current_user.roles]
    
    query = db.query(Document)
    
    # Restrict Client role users to their company name
    if "Admin" not in user_roles and "Financial Analyst" not in user_roles and "Auditor" not in user_roles:
        if "Client" in user_roles:
            if company_name and company_name.lower() != current_user.company.lower():
                return []
            company_name = current_user.company
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied."
            )
            
    # Apply filters
    if title:
        query = query.filter(Document.title.ilike(f"%{title}%"))
    if company_name:
        query = query.filter(Document.company_name.ilike(f"%{company_name}%"))
    if document_type:
        query = query.filter(Document.document_type.ilike(f"%{document_type}%"))
    if uploaded_by:
        query = query.join(User, Document.uploaded_by == User.id).filter(User.email.ilike(f"%{uploaded_by}%"))
        
    documents = query.all()
    
    response = []
    for doc in documents:
        uploader_email = doc.uploader.email if doc.uploader else "Unknown"
        response.append(DocumentResponse(
            id=doc.id,
            title=doc.title,
            company_name=doc.company_name,
            document_type=doc.document_type,
            uploaded_by=uploader_email,
            created_at=doc.created_at
        ))
        
    return response

@router.get("/{document_id}", response_model=DocumentResponse)
def get_document_details(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(all_authenticated)
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
        
    # Check permissions
    user_roles = [r.name for r in current_user.roles]
    if "Admin" not in user_roles and "Financial Analyst" not in user_roles and "Auditor" not in user_roles:
        if "Client" in user_roles:
            if doc.company_name != current_user.company:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not authorized to view this document's details."
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied."
            )
            
    uploader_email = doc.uploader.email if doc.uploader else "Unknown"
    return DocumentResponse(
        id=doc.id,
        title=doc.title,
        company_name=doc.company_name,
        document_type=doc.document_type,
        uploaded_by=uploader_email,
        created_at=doc.created_at
    )

@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_only)
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
        
    # Delete file from local storage
    if os.path.exists(doc.file_path):
        try:
            os.remove(doc.file_path)
        except Exception as e:
            # We can log and proceed, or fail. Proceeding is safer.
            pass
            
    # Delete from Qdrant vector database
    try:
        vector_store_service.delete_document(document_id)
    except Exception as e:
        # Vector store deletion failed (maybe not indexed yet)
        pass
        
    # Delete from SQLite db
    db.delete(doc)
    db.commit()
    
    return {"message": "Document and all its vector index chunks successfully deleted."}
