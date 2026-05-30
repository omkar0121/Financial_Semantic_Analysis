from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models import User, Role
from app.schemas import RoleCreate, RoleResponse, UserAssignRole
from app.security import RoleChecker, get_current_user

# Restriction: Only Admins can manage roles and assign them
admin_checker = RoleChecker(allowed_roles=["Admin"])

router = APIRouter(tags=["Roles & Permissions"])

@router.post("/roles/create", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
def create_role(role_in: RoleCreate, db: Session = Depends(get_db), current_user: User = Depends(admin_checker)):
    # Check if role already exists
    existing_role = db.query(Role).filter(Role.name == role_in.name).first()
    if existing_role:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Role already exists"
        )
        
    new_role = Role(
        name=role_in.name,
        description=role_in.description
    )
    db.add(new_role)
    db.commit()
    db.refresh(new_role)
    return new_role

@router.post("/users/assign-role", status_code=status.HTTP_200_OK)
def assign_role(assignment: UserAssignRole, db: Session = Depends(get_db), current_user: User = Depends(admin_checker)):
    # Find user
    user = db.query(User).filter(User.id == assignment.user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {assignment.user_id} not found"
        )
        
    # Find role
    role = db.query(Role).filter(Role.name == assignment.role_name).first()
    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Role '{assignment.role_name}' not found"
        )
        
    # Add role to user if not already assigned
    if role not in user.roles:
        user.roles.append(role)
        db.commit()
        
    return {"message": f"Role '{assignment.role_name}' successfully assigned to user {user.email}"}

@router.get("/users/{id}/roles", response_model=List[RoleResponse])
def get_user_roles(id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # Ensure user is Admin or the user requesting their own details
    user_roles = [r.name for r in current_user.roles]
    if "Admin" not in user_roles and current_user.id != id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view other users' roles"
        )
        
    user = db.query(User).filter(User.id == id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {id} not found"
        )
        
    return user.roles

@router.get("/users/{id}/permissions", response_model=List[str])
def get_user_permissions(id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # Ensure user is Admin or the user requesting their own details
    user_roles_names = [r.name for r in current_user.roles]
    if "Admin" not in user_roles_names and current_user.id != id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view other users' permissions"
        )
        
    user = db.query(User).filter(User.id == id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {id} not found"
        )
        
    # Standard role-to-permission mapping
    permissions_map = {
        "Admin": ["admin:all", "document:read", "document:write", "document:delete", "rag:index", "rag:search", "roles:manage"],
        "Financial Analyst": ["document:read", "document:write", "rag:index", "rag:search"],
        "Auditor": ["document:read", "rag:search"],
        "Client": ["document:read_company", "rag:search_company"]
    }
    
    assigned_permissions = set()
    for role in user.roles:
        perms = permissions_map.get(role.name, [])
        for perm in perms:
            assigned_permissions.add(perm)
            
    return list(assigned_permissions)
