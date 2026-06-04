"""
Authentication and Authorization Manager.

Provides:
- JWT-based authentication
- Role-based access control (RBAC)
- Permission management
- Session management
"""

import base64
import hashlib
import time
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Union
from uuid import UUID, uuid4

from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, Field

from config.settings import get_settings


class Role(str, Enum):
    """User roles."""

    ADMIN = "admin"
    OPERATOR = "operator"
    DEVELOPER = "developer"
    VIEWER = "viewer"
    AGENT = "agent"  # For agent-to-agent auth


class Permission(str, Enum):
    """Permissions."""

    # Agent permissions
    AGENT_CREATE = "agent:create"
    AGENT_READ = "agent:read"
    AGENT_UPDATE = "agent:update"
    AGENT_DELETE = "agent:delete"
    AGENT_EXECUTE = "agent:execute"

    # Message permissions
    MESSAGE_SEND = "message:send"
    MESSAGE_READ = "message:read"

    # Checkpoint permissions
    CHECKPOINT_CREATE = "checkpoint:create"
    CHECKPOINT_READ = "checkpoint:read"
    CHECKPOINT_RESTORE = "checkpoint:restore"
    CHECKPOINT_DELETE = "checkpoint:delete"

    # Admin permissions
    SYSTEM_CONFIGURE = "system:configure"
    USER_MANAGE = "user:manage"
    METRICS_READ = "metrics:read"


# Role to permissions mapping
ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.ADMIN: set(Permission),  # All permissions
    Role.OPERATOR: {
        Permission.AGENT_CREATE,
        Permission.AGENT_READ,
        Permission.AGENT_UPDATE,
        Permission.AGENT_EXECUTE,
        Permission.MESSAGE_SEND,
        Permission.MESSAGE_READ,
        Permission.CHECKPOINT_CREATE,
        Permission.CHECKPOINT_READ,
        Permission.CHECKPOINT_RESTORE,
        Permission.METRICS_READ,
    },
    Role.DEVELOPER: {
        Permission.AGENT_CREATE,
        Permission.AGENT_READ,
        Permission.AGENT_UPDATE,
        Permission.AGENT_EXECUTE,
        Permission.MESSAGE_SEND,
        Permission.MESSAGE_READ,
        Permission.CHECKPOINT_READ,
        Permission.METRICS_READ,
    },
    Role.VIEWER: {
        Permission.AGENT_READ,
        Permission.MESSAGE_READ,
        Permission.CHECKPOINT_READ,
        Permission.METRICS_READ,
    },
    Role.AGENT: {
        Permission.AGENT_READ,
        Permission.MESSAGE_SEND,
        Permission.MESSAGE_READ,
        Permission.CHECKPOINT_CREATE,
        Permission.CHECKPOINT_READ,
    },
}


class User(BaseModel):
    """User model."""

    user_id: UUID = Field(default_factory=uuid4)
    username: str
    email: str
    hashed_password: str
    roles: List[Role] = Field(default_factory=list)
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_login: Optional[datetime] = None


class Token(BaseModel):
    """Access token."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenPayload(BaseModel):
    """JWT token payload."""

    sub: str  # Subject (user ID)
    exp: Union[int, float]  # Expiration (Unix timestamp)
    iat: Union[int, float]  # Issued at (Unix timestamp)
    roles: List[str]
    session_id: str


class Session(BaseModel):
    """User session."""

    session_id: UUID = Field(default_factory=uuid4)
    user_id: UUID
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    is_active: bool = Field(default=True)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AuthManager:
    """
    Authentication and authorization manager.
    """

    def __init__(self):
        self.settings = get_settings()
        # Use sha256_crypt instead of bcrypt to avoid passlib/bcrypt version incompatibility
        self.pwd_context = CryptContext(schemes=["sha256_crypt"], deprecated="auto")

        # In-memory user store (use database in production)
        self._users: Dict[UUID, User] = {}
        self._sessions: Dict[UUID, Session] = {}
        self._username_index: Dict[str, UUID] = {}

    def hash_password(self, password: str) -> str:
        """Hash a password."""
        return self.pwd_context.hash(password)

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify a password against a hash."""
        return self.pwd_context.verify(plain_password, hashed_password)

    def create_user(
        self,
        username: str,
        email: str,
        password: str,
        roles: List[Role],
    ) -> User:
        """Create a new user."""
        # Check if username exists
        if username in self._username_index:
            raise ValueError(f"Username {username} already exists")

        user = User(
            username=username,
            email=email,
            hashed_password=self.hash_password(password),
            roles=roles,
        )

        self._users[user.user_id] = user
        self._username_index[username] = user.user_id

        return user

    def authenticate_user(self, username: str, password: str) -> Optional[User]:
        """Authenticate a user."""
        user_id = self._username_index.get(username)
        if not user_id:
            return None

        user = self._users.get(user_id)
        if not user:
            return None

        if not self.verify_password(password, user.hashed_password):
            return None

        if not user.is_active:
            return None

        # Update last login
        user.last_login = datetime.now(timezone.utc)

        return user

    def create_access_token(self, user: User) -> Token:
        """Create a JWT access token."""
        # Create session
        now = datetime.now(timezone.utc)
        session = Session(
            user_id=user.user_id,
            expires_at=now + timedelta(minutes=self.settings.jwt_expiration_minutes),
        )
        self._sessions[session.session_id] = session

        # Create token payload with Unix timestamps for JWT compatibility
        payload = TokenPayload(
            sub=str(user.user_id),
            exp=int(session.expires_at.timestamp()),
            iat=int(now.timestamp()),
            roles=[role.value for role in user.roles],
            session_id=str(session.session_id),
        )

        # Encode JWT
        token = jwt.encode(
            payload.model_dump(),
            self.settings.secret_key,
            algorithm=self.settings.jwt_algorithm,
        )

        return Token(
            access_token=token,
            expires_in=self.settings.jwt_expiration_minutes * 60,
        )

    def verify_token(self, token: str) -> Optional[TokenPayload]:
        """Verify and decode a JWT token."""
        try:
            payload_dict = jwt.decode(
                token,
                self.settings.secret_key,
                algorithms=[self.settings.jwt_algorithm],
            )

            payload = TokenPayload(**payload_dict)

            # Check expiration (compare Unix timestamps)
            current_time = int(time.time())
            if payload.exp < current_time:
                return None

            # Check session
            session_id = UUID(payload.session_id)
            session = self._sessions.get(session_id)
            if not session or not session.is_active:
                return None

            return payload

        except JWTError:
            return None
        except (ValueError, TypeError):
            return None

    def get_user_permissions(self, user: User) -> Set[Permission]:
        """Get all permissions for a user."""
        permissions = set()
        for role in user.roles:
            permissions.update(ROLE_PERMISSIONS.get(role, set()))
        return permissions

    def check_permission(self, user: User, permission: Permission) -> bool:
        """Check if user has a specific permission."""
        user_permissions = self.get_user_permissions(user)
        return permission in user_permissions

    def require_permission(self, user: User, permission: Permission) -> None:
        """Require a permission, raise error if not granted."""
        if not self.check_permission(user, permission):
            raise PermissionError(
                f"User {user.username} does not have permission {permission.value}"
            )

    def revoke_session(self, session_id: UUID) -> bool:
        """Revoke a session."""
        session = self._sessions.get(session_id)
        if session:
            session.is_active = False
            return True
        return False

    def create_agent_token(self, agent_id: UUID) -> Token:
        """Create a token for agent-to-agent authentication."""
        # Create a synthetic user for the agent
        user = User(
            user_id=agent_id,
            username=f"agent_{agent_id}",
            email=f"agent_{agent_id}@system",
            hashed_password="",  # No password for agents
            roles=[Role.AGENT],
        )

        return self.create_access_token(user)


# Global auth manager instance
_global_auth_manager: Optional[AuthManager] = None


def get_auth_manager() -> AuthManager:
    """Get the global auth manager instance."""
    global _global_auth_manager
    if _global_auth_manager is None:
        _global_auth_manager = AuthManager()
    return _global_auth_manager
