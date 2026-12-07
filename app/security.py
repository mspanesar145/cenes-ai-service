from dataclasses import dataclass
from uuid import UUID
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from .config import settings

@dataclass(frozen=True)
class Principal:
    user_id: str
    token: str

bearer = HTTPBearer()
keys = jwt.PyJWKClient(settings.jwks_url, timeout=5)

def authenticate(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> Principal:
    token = credentials.credentials
    if settings.mock_mode and token == 'local-demo':
        return Principal('00000000-0000-4000-8000-000000000001', token)
    if not settings.jwt_issuer:
        raise HTTPException(503, 'JWT issuer not configured')
    try:
        key = keys.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=['RS256'], issuer=settings.jwt_issuer,
                            audience=settings.jwt_audience or None,
                            options={'require':['exp','sub','iss'], 'verify_aud':bool(settings.jwt_audience)})
        return Principal(str(UUID(claims['sub'])), token)
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(401, 'Invalid access token') from None
