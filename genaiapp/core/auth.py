"""
Authentication Service
File: genaiapp/auth.py
"""

import hashlib
import secrets
from fastapi import HTTPException, Header, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from genaiapp.database.models import Company
from genaiapp.database.db import get_db
from genaiapp.utils.logger import get_logger

logger = get_logger(__name__)

def hash_secret_key(secret_key: str) -> str:
    """Hash secret key using SHA-256"""
    return hashlib.sha256(secret_key.encode()).hexdigest()


def generate_secret_key() -> str:
    """Generate a new secret key"""
    return secrets.token_urlsafe(32)


async def verify_secret_key(
    x_secret_key: str = Header(..., alias="X-Secret-Key"),
    # x_org_id: str = Header(..., alias="X-Org-ID"),
    db: AsyncSession = Depends(get_db),
) -> Company:
    """
    Verify secret key and return company info
    
    Headers required:
    - X-Secret-Key: Company's secret key
    - X-Org-ID: Organization ID
    """
    try:
        # Hash the provided secret key
        hashed_key = x_secret_key
        logger.debug(f"Verifying secret key: {hashed_key}")
        # Query company
        

        result = await db.execute(
            select(Company).where(
                # Company.org_id == x_org_id,
                Company.secret_key == hashed_key,
            )
        )
        company = result.scalar_one_or_none() 
        if not company:
            logger.warning("Authentication failed: invalid secret key provided")
            raise HTTPException(
                status_code=401,
                detail="Invalid secret key"
            )
        
        if not company.is_active:
            logger.warning(
                f"Authentication denied: company '{company.client_name}' account is inactive"
            )
            raise HTTPException(
                status_code=403,
                detail="Access denied. Your company account is inactive. Please contact support."
            )
        logger.info(f"Authentication successful for company: {company.client_name}")
        return company
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Auth error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Authentication failed")