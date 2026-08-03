from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt
from jose.exceptions import JWTError, ExpiredSignatureError
import requests
from genaiapp.core.config import settings
from genaiapp.utils.logger import get_logger

logger = get_logger(__name__)
security = HTTPBearer()

CLIENT_ID = settings.WORKOS_CLIENT_ID

#  Correct JWKS URL — Client ID appended at the end
JWKS_URL = f"https://api.workos.com/sso/jwks/{CLIENT_ID}"

# Correct Issuer — matches exactly what's inside your token
ISSUER = f"https://api.workos.com/user_management/{CLIENT_ID}"


def get_jwks():
    res = requests.get(JWKS_URL, timeout=20)
    if res.status_code != 200:
        logger.error(f"Failed to fetch JWKS (HTTP {res.status_code}): {res.text}") 
        raise HTTPException(
            status_code=401,
            detail=f"Failed to fetch JWKS (HTTP {res.status_code}): {res.text}"
        )
    logger.debug("JWKS fetched successfully")    
    return res.json()


def verify_and_decode_jwt(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    try:
        token = credentials.credentials

        header = jwt.get_unverified_header(token)
        kid = header.get("kid")

        jwks = get_jwks()
        key = next((k for k in jwks["keys"] if k["kid"] == kid), None)

        if not key:
            logger.warning(f"Public key not found for kid: {kid}")
            raise HTTPException(
                status_code=401,
                detail=f"Public key not found for kid: {kid}"
            )

        #  No audience validation — WorkOS User Management JWTs have no `aud` claim
        payload = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer=ISSUER,
            options={"verify_aud": False}
        )
        logger.info(f"JWT verified successfully for sub: {payload.get('sub')}")
        return payload

    except ExpiredSignatureError:
        logger.warning("JWT verification failed: token has expired")
        raise HTTPException(status_code=401, detail="Token has expired")

    except JWTError as e:
        logger.error(f"JWT verification failed: {e}", exc_info=True)
        raise HTTPException(status_code=401, detail=f"Invalid token: {str(e)}")