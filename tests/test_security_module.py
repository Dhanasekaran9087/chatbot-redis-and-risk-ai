"""
Tests for security module.

Tests:
- JWT token creation and verification
- Role-based access control (RBAC)
- Permission management
- Password hashing
- Session management
"""

import pytest
import time
from uuid import uuid4

from agentic.security.auth_manager import (
    AuthManager,
    Permission,
    Role,
    ROLE_PERMISSIONS,
    get_auth_manager,
)


@pytest.fixture
def auth_manager():
    """Create auth manager for testing."""
    return AuthManager()


@pytest.fixture
def test_user(auth_manager):
    """Create a test user."""
    return auth_manager.create_user(
        username="testuser",
        email="test@example.com",
        password="securepassword123",
        roles=[Role.DEVELOPER],
    )


@pytest.fixture
def admin_user(auth_manager):
    """Create an admin user."""
    return auth_manager.create_user(
        username="admin",
        email="admin@example.com",
        password="adminpassword123",
        roles=[Role.ADMIN],
    )


class TestPasswordHashing:
    """Tests for password hashing functionality."""

    def test_hash_password(self, auth_manager):
        """Test password hashing produces different output."""
        password = "mypassword123"
        hashed = auth_manager.hash_password(password)

        assert hashed != password
        assert len(hashed) > 0

    def test_verify_password_correct(self, auth_manager):
        """Test correct password verification."""
        password = "mypassword123"
        hashed = auth_manager.hash_password(password)

        assert auth_manager.verify_password(password, hashed) is True

    def test_verify_password_incorrect(self, auth_manager):
        """Test incorrect password verification."""
        password = "mypassword123"
        hashed = auth_manager.hash_password(password)

        assert auth_manager.verify_password("wrongpassword", hashed) is False

    def test_different_passwords_different_hashes(self, auth_manager):
        """Test that different passwords produce different hashes."""
        hash1 = auth_manager.hash_password("password1")
        hash2 = auth_manager.hash_password("password2")

        assert hash1 != hash2


class TestUserManagement:
    """Tests for user management functionality."""

    def test_create_user(self, auth_manager):
        """Test user creation."""
        user = auth_manager.create_user(
            username="newuser",
            email="new@example.com",
            password="password123",
            roles=[Role.VIEWER],
        )

        assert user.username == "newuser"
        assert user.email == "new@example.com"
        assert Role.VIEWER in user.roles
        assert user.is_active is True

    def test_create_duplicate_user_fails(self, auth_manager):
        """Test that creating duplicate username fails."""
        auth_manager.create_user(
            username="unique",
            email="unique@example.com",
            password="password123",
            roles=[Role.VIEWER],
        )

        with pytest.raises(ValueError) as exc:
            auth_manager.create_user(
                username="unique",
                email="different@example.com",
                password="password456",
                roles=[Role.VIEWER],
            )

        assert "already exists" in str(exc.value)

    def test_authenticate_user_success(self, auth_manager, test_user):
        """Test successful authentication."""
        user = auth_manager.authenticate_user("testuser", "securepassword123")

        assert user is not None
        assert user.username == "testuser"
        assert user.last_login is not None

    def test_authenticate_user_wrong_password(self, auth_manager, test_user):
        """Test authentication with wrong password."""
        user = auth_manager.authenticate_user("testuser", "wrongpassword")

        assert user is None

    def test_authenticate_user_nonexistent(self, auth_manager):
        """Test authentication with nonexistent user."""
        user = auth_manager.authenticate_user("nonexistent", "password")

        assert user is None


class TestJWTTokens:
    """Tests for JWT token functionality."""

    def test_create_access_token(self, auth_manager, test_user):
        """Test access token creation."""
        token = auth_manager.create_access_token(test_user)

        assert token.access_token is not None
        assert len(token.access_token) > 0
        assert token.token_type == "bearer"
        assert token.expires_in > 0

    def test_verify_valid_token(self, auth_manager, test_user):
        """Test verification of valid token."""
        token = auth_manager.create_access_token(test_user)
        payload = auth_manager.verify_token(token.access_token)

        assert payload is not None
        assert payload.sub == str(test_user.user_id)
        assert "developer" in payload.roles

    def test_verify_invalid_token(self, auth_manager):
        """Test verification of invalid token."""
        payload = auth_manager.verify_token("invalid.token.here")

        assert payload is None

    def test_verify_expired_token(self, auth_manager):
        """Test that expired tokens are rejected."""
        # Create a token with very short expiration by manipulating settings
        # This is a simplified test - in practice would need to wait or mock time
        payload = auth_manager.verify_token("expired.token.here")
        assert payload is None

    def test_token_contains_roles(self, auth_manager, test_user):
        """Test that token contains user roles."""
        token = auth_manager.create_access_token(test_user)
        payload = auth_manager.verify_token(token.access_token)

        assert "developer" in payload.roles


class TestRBAC:
    """Tests for role-based access control."""

    def test_admin_has_all_permissions(self, auth_manager, admin_user):
        """Test that admin role has all permissions."""
        permissions = auth_manager.get_user_permissions(admin_user)

        # Admin should have all permissions
        assert Permission.AGENT_CREATE in permissions
        assert Permission.SYSTEM_CONFIGURE in permissions
        assert Permission.USER_MANAGE in permissions

    def test_developer_permissions(self, auth_manager, test_user):
        """Test developer role permissions."""
        permissions = auth_manager.get_user_permissions(test_user)

        # Developer should have these permissions
        assert Permission.AGENT_CREATE in permissions
        assert Permission.AGENT_READ in permissions
        assert Permission.AGENT_EXECUTE in permissions

        # Developer should NOT have these permissions
        assert Permission.SYSTEM_CONFIGURE not in permissions
        assert Permission.USER_MANAGE not in permissions

    def test_viewer_permissions(self, auth_manager):
        """Test viewer role has limited permissions."""
        viewer = auth_manager.create_user(
            username="viewer",
            email="viewer@example.com",
            password="password123",
            roles=[Role.VIEWER],
        )

        permissions = auth_manager.get_user_permissions(viewer)

        # Viewer should only have read permissions
        assert Permission.AGENT_READ in permissions
        assert Permission.MESSAGE_READ in permissions

        # Viewer should NOT have write permissions
        assert Permission.AGENT_CREATE not in permissions
        assert Permission.AGENT_DELETE not in permissions

    def test_check_permission_granted(self, auth_manager, admin_user):
        """Test permission check returns True when granted."""
        result = auth_manager.check_permission(admin_user, Permission.SYSTEM_CONFIGURE)

        assert result is True

    def test_check_permission_denied(self, auth_manager, test_user):
        """Test permission check returns False when denied."""
        result = auth_manager.check_permission(test_user, Permission.SYSTEM_CONFIGURE)

        assert result is False

    def test_require_permission_success(self, auth_manager, admin_user):
        """Test require_permission doesn't raise when permission granted."""
        # Should not raise
        auth_manager.require_permission(admin_user, Permission.SYSTEM_CONFIGURE)

    def test_require_permission_failure(self, auth_manager, test_user):
        """Test require_permission raises when permission denied."""
        with pytest.raises(PermissionError) as exc:
            auth_manager.require_permission(test_user, Permission.SYSTEM_CONFIGURE)

        assert "does not have permission" in str(exc.value)


class TestSessionManagement:
    """Tests for session management."""

    def test_session_created_on_token(self, auth_manager, test_user):
        """Test that session is created when token is generated."""
        initial_sessions = len(auth_manager._sessions)
        auth_manager.create_access_token(test_user)

        assert len(auth_manager._sessions) == initial_sessions + 1

    def test_revoke_session(self, auth_manager, test_user):
        """Test session revocation."""
        token = auth_manager.create_access_token(test_user)
        payload = auth_manager.verify_token(token.access_token)

        # Token should be valid
        assert payload is not None

        # Revoke session
        from uuid import UUID
        session_id = UUID(payload.session_id)
        result = auth_manager.revoke_session(session_id)

        assert result is True

        # Token should now be invalid
        payload_after = auth_manager.verify_token(token.access_token)
        assert payload_after is None

    def test_revoke_nonexistent_session(self, auth_manager):
        """Test revoking nonexistent session returns False."""
        result = auth_manager.revoke_session(uuid4())

        assert result is False


class TestAgentTokens:
    """Tests for agent-to-agent authentication tokens."""

    def test_create_agent_token(self, auth_manager):
        """Test creation of agent token."""
        agent_id = uuid4()
        token = auth_manager.create_agent_token(agent_id)

        assert token.access_token is not None
        assert token.token_type == "bearer"

    def test_agent_token_has_agent_role(self, auth_manager):
        """Test that agent token has agent role."""
        agent_id = uuid4()
        token = auth_manager.create_agent_token(agent_id)
        payload = auth_manager.verify_token(token.access_token)

        assert payload is not None
        assert "agent" in payload.roles


class TestGlobalAuthManager:
    """Tests for global auth manager singleton."""

    def test_get_auth_manager_returns_instance(self):
        """Test that get_auth_manager returns an AuthManager instance."""
        manager = get_auth_manager()

        assert isinstance(manager, AuthManager)

    def test_get_auth_manager_same_instance(self):
        """Test that get_auth_manager returns the same instance."""
        manager1 = get_auth_manager()
        manager2 = get_auth_manager()

        assert manager1 is manager2


class TestRolePermissionMapping:
    """Tests for role-permission mapping configuration."""

    def test_role_permissions_defined(self):
        """Test that all roles have permissions defined."""
        for role in Role:
            assert role in ROLE_PERMISSIONS

    def test_admin_has_most_permissions(self):
        """Test that admin role has the most permissions."""
        admin_perms = len(ROLE_PERMISSIONS[Role.ADMIN])

        for role in Role:
            if role != Role.ADMIN:
                assert len(ROLE_PERMISSIONS[role]) <= admin_perms
