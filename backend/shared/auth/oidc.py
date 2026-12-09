"""OIDC access-token verification. Audience comes from this process environment."""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from backend.shared.config import settings

_bearer = HTTPBearer(auto_error=False)
_jwks_client = None


def verify_access_token(token):
    global _jwks_client
    if not token:
        raise HTTPException(401, 'Missing access token')
    try:
        if _jwks_client is None:
            _jwks_client = jwt.PyJWKClient(settings.OIDC_JWKS_URL, cache_jwk_set=True, lifespan=300)
        key = _jwks_client.get_signing_key_from_jwt(token)
        return jwt.decode(token, key.key, algorithms=['RS256', 'ES256'],
                          issuer=settings.OIDC_ISSUER, audience=settings.OIDC_AUDIENCE,
                          options={'require': ['exp', 'iat', 'iss', 'sub', 'aud']})
    except (jwt.PyJWTError, jwt.exceptions.PyJWKClientError, ValueError) as exc:
        raise HTTPException(401, 'Invalid or expired access token') from exc


def principal(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)):
    return verify_access_token(credentials.credentials if credentials else None)
