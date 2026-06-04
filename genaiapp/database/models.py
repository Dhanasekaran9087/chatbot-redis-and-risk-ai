"""
Database Models
File: genaiapp/database/models.py
"""

from datetime import datetime
from sqlalchemy import Column, String, DateTime, Boolean, Integer, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.dialects.postgresql import UUID
import uuid

Base = declarative_base()


class Company(Base):
    """Company/Organization table"""
    __tablename__ = "app_client"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    client_name = Column(String(255), nullable=False)
    secret_key = Column(String(500), nullable=False)  # Hashed secret key
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class DocumentUpload(Base):
    """Document upload tracking table"""
    __tablename__ = "document_uploads"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(String(255), unique=True, nullable=False, index=True)
    org_id = Column(String(100), nullable=False, index=True)
    user_id = Column(String(100), nullable=False, index=True)
    user_role = Column(String(50), nullable=False)
    
    document_name = Column(String(500), nullable=False)
    document_url = Column(Text, nullable=False)
    
    status = Column(String(50), default="processing")  # processing, completed, failed
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class DocumentUpdateLog(Base):
    __tablename__ = "document_update_log"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    org_id = Column(String, nullable=False)
    document_id = Column(String, nullable=False)

    action = Column(String, nullable=False)  
    # values: "ADD", "UPDATE", "DELETE"

    changed_by_user_id = Column(String, nullable=False)
    changed_by_user_role = Column(String, nullable=False)

    changed_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    old_document_url = Column(String, nullable=True)
    new_document_url = Column(String, nullable=True)

    old_document_name = Column(String, nullable=True)
    new_document_name = Column(String, nullable=True)