from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.config import settings
from app.database import engine, Base, SessionLocal
from app.models import Role, User
from app.security import get_password_hash
from app.routers import auth, roles, documents, rag

# Initialize database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="A semantic analysis and management system for financial documents.",
    version="1.0.0"
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(auth.router)
app.include_router(roles.router)
app.include_router(documents.router)
app.include_router(rag.router)

@app.on_event("startup")
def startup_event():
    """Seed initial roles and a default Admin user if they do not exist."""
    db: Session = SessionLocal()
    try:
        # Seed Roles
        default_roles = {
            "Admin": "Full administrative access and user control.",
            "Financial Analyst": "Upload, edit, and search financial documents.",
            "Auditor": "View documents and perform semantic search/retrieval.",
            "Client": "Access and search own company documents."
        }
        
        db_roles = {}
        for role_name, description in default_roles.items():
            role = db.query(Role).filter(Role.name == role_name).first()
            if not role:
                role = Role(name=role_name, description=description)
                db.add(role)
                db.commit()
                db.refresh(role)
            db_roles[role_name] = role
            
        # Seed Default Admin User
        admin_email = "admin@financial.com"
        admin_user = db.query(User).filter(User.email == admin_email).first()
        if not admin_user:
            admin_pwd_hash = get_password_hash("adminpassword123")
            admin_user = User(
                email=admin_email,
                hashed_password=admin_pwd_hash,
                company="FinancialCorp",
                is_active=True
            )
            db.add(admin_user)
            db.commit()
            db.refresh(admin_user)
            
            # Assign Admin Role
            admin_user.roles.append(db_roles["Admin"])
            db.commit()
            print(f"Seeded default admin user: {admin_email} / adminpassword123")
            
    except Exception as e:
        print(f"Error seeding initial database state: {e}")
        db.rollback()
    finally:
        db.close()

@app.get("/")
def read_root():
    return {
        "message": f"Welcome to the {settings.PROJECT_NAME}!",
        "documentation": "/docs"
    }
