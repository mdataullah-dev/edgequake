# edgequake.auth.jwt_service — JWT generation and verification (1:1 with Rust edgequake-auth JwtService)

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional
from uuid import UUID, uuid4

from jose import jwt
from jose.exceptions import ExpiredSignatureError, JWTError

from .error import AuthError

# Algorithm and claim keys (match Rust)
ALGORITHM = "HS256"
CLAIM_SUB = "sub"
CLAIM_ROLE = "role"
CLAIM_EXP = "exp"
CLAIM_IAT = "iat"
CLAIM_NBF = "nbf"
CLAIM_JTI = "jti"
CLAIM_ISS = "iss"
CLAIM_AUD = "aud"
CLAIM_TENANT_ID = "tenant_id"
CLAIM_WORKSPACE_ID = "workspace_id"
CLAIM_METADATA = "metadata"

# 30s leeway for clock skew (1:1 with Rust validation.leeway = 30)
JWT_LEEWAY_SECONDS = 30


@dataclass
class JwtClaims:
    """Decoded JWT claims (1:1 with Rust Claims)."""

    sub: str
    role: str
    iat: int
    exp: int
    nbf: int
    jti: str
    iss: Optional[str] = None
    aud: Optional[list] = None
    tenant_id: Optional[str] = None
    workspace_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    @property
    def user_id(self) -> str:
        return self.sub

    def user_id_uuid(self) -> Optional[UUID]:
        try:
            return UUID(self.sub)
        except (ValueError, TypeError):
            return None

    def is_expired(self) -> bool:
        return time.time() > (self.exp + JWT_LEEWAY_SECONDS)

    def expires_in(self) -> int:
        return int(self.exp - time.time())


class JwtService:
    """JWT encode/decode with configurable secret and expiry (1:1 with Rust JwtService)."""

    def __init__(
        self,
        secret: str,
        expiry_seconds: int = 86400,
    ) -> None:
        self._secret = secret
        self._expiry_seconds = expiry_seconds

    def generate_token(self, user_id: UUID, role: str) -> str:
        """Generate a JWT access token (1:1 with Rust generate_token)."""
        now = int(time.time())
        payload = {
            CLAIM_SUB: str(user_id),
            CLAIM_ROLE: role,
            CLAIM_IAT: now,
            CLAIM_EXP: now + self._expiry_seconds,
            CLAIM_NBF: now,
            CLAIM_JTI: str(uuid4()),
        }
        return jwt.encode(payload, self._secret, algorithm=ALGORITHM)

    def generate_token_with_claims(self, claims: JwtClaims) -> str:
        """Encode custom claims (1:1 with Rust generate_token_with_claims)."""
        payload = {
            CLAIM_SUB: claims.sub,
            CLAIM_ROLE: claims.role,
            CLAIM_IAT: claims.iat,
            CLAIM_EXP: claims.exp,
            CLAIM_NBF: claims.nbf,
            CLAIM_JTI: claims.jti,
        }
        if claims.iss is not None:
            payload[CLAIM_ISS] = claims.iss
        if claims.aud is not None:
            payload[CLAIM_AUD] = claims.aud
        if claims.tenant_id is not None:
            payload[CLAIM_TENANT_ID] = claims.tenant_id
        if claims.workspace_id is not None:
            payload[CLAIM_WORKSPACE_ID] = claims.workspace_id
        if claims.metadata is not None:
            payload[CLAIM_METADATA] = claims.metadata
        return jwt.encode(payload, self._secret, algorithm=ALGORITHM)

    def verify_token(self, token: str) -> JwtClaims:
        """Verify and decode JWT; raises AuthError on invalid/expired (1:1 with Rust verify_token)."""
        try:
            # Decode with exp/nbf disabled so we can apply 30s leeway ourselves
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                options={"verify_exp": False, "verify_nbf": False},
            )
        except ExpiredSignatureError:
            raise AuthError.token_expired()
        except JWTError as e:
            raise AuthError.invalid_token(str(e))
        except Exception as e:
            raise AuthError.invalid_token(str(e))

        now = time.time()
        exp = payload.get(CLAIM_EXP)
        nbf = payload.get(CLAIM_NBF)
        if exp is not None and now > exp + JWT_LEEWAY_SECONDS:
            raise AuthError.token_expired()
        if nbf is not None and now < nbf - JWT_LEEWAY_SECONDS:
            raise AuthError.invalid_token("Token not yet valid")

        sub = payload.get(CLAIM_SUB)
        if not sub:
            raise AuthError.invalid_token("Missing sub")
        role = payload.get(CLAIM_ROLE, "user")
        iat = payload.get(CLAIM_IAT, 0)
        exp_val = payload.get(CLAIM_EXP, 0)
        nbf_val = payload.get(CLAIM_NBF, iat)
        jti = payload.get(CLAIM_JTI, str(uuid4()))

        return JwtClaims(
            sub=sub,
            role=str(role),
            iat=iat,
            exp=exp_val,
            nbf=nbf_val,
            jti=jti,
            iss=payload.get(CLAIM_ISS),
            aud=payload.get(CLAIM_AUD),
            tenant_id=payload.get(CLAIM_TENANT_ID),
            workspace_id=payload.get(CLAIM_WORKSPACE_ID),
            metadata=payload.get(CLAIM_METADATA),
        )

    def refresh_token(self, claims: JwtClaims) -> str:
        """Generate new access token from valid claims (1:1 with Rust refresh_token)."""
        now = int(time.time())
        new_exp = now + self._expiry_seconds
        new_claims = JwtClaims(
            sub=claims.sub,
            role=claims.role,
            iat=now,
            exp=new_exp,
            nbf=now,
            jti=str(uuid4()),
            iss=claims.iss,
            aud=claims.aud,
            tenant_id=claims.tenant_id,
            workspace_id=claims.workspace_id,
            metadata=claims.metadata,
        )
        return self.generate_token_with_claims(new_claims)

    def expiry_seconds(self) -> int:
        return self._expiry_seconds


def create_jwt_service_from_env() -> JwtService:
    """Create JwtService from JWT_SECRET and JWT_EXPIRY_HOURS (1:1 with Rust from_env)."""
    secret = os.environ.get("JWT_SECRET", "change-me-in-production-256-bit-secret-key")
    hours = int(os.environ.get("JWT_EXPIRY_HOURS", "24"))
    return JwtService(secret=secret, expiry_seconds=hours * 3600)
