# 🔒 Security Guide

Comprehensive security best practices for the Agentic AI Framework.

## Table of Contents

- [Security Architecture](#security-architecture)
- [Authentication & Authorization](#authentication--authorization)
- [Code Execution Security](#code-execution-security)
- [Network Security](#network-security)
- [Data Protection](#data-protection)
- [Secrets Management](#secrets-management)
- [Security Monitoring](#security-monitoring)
- [Security Checklist](#security-checklist)

## 🏛️ Security Architecture

### Defense in Depth

The framework implements multiple layers of security:

```
┌──────────────────────────────────────────┐
│ Application Layer                         │
│  - Input validation                       │
│  - Output encoding                        │
│  - Session management                     │
└───────────────┬──────────────────────────┘
                │
┌───────────────▼──────────────────────────┐
│ Agent Layer                               │
│  - Sandboxed execution                    │
│  - Resource limits                        │
│  - Permission management                  │
└───────────────┬──────────────────────────┘
                │
┌───────────────▼──────────────────────────┐
│ Communication Layer                       │
│  - Message validation                     │
│  - Encryption in transit                  │
│  - Rate limiting                          │
└───────────────┬──────────────────────────┘
                │
┌───────────────▼──────────────────────────┐
│ Data Layer                                │
│  - Encryption at rest                     │
│  - Access control                         │
│  - Audit logging                          │
└──────────────────────────────────────────┘
```

### Security Principles

1. **Least Privilege**: Agents have minimum required permissions
2. **Fail Secure**: Errors result in secure state
3. **Zero Trust**: Never trust, always verify
4. **Defense in Depth**: Multiple security layers
5. **Secure by Default**: Secure configuration out-of-the-box

## 🔐 Authentication & Authorization

### JWT-based Authentication

```python
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from datetime import datetime, timedelta

security = HTTPBearer()

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

def create_access_token(data: dict):
    """Create JWT access token."""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Verify JWT token."""
    try:
        token = credentials.credentials
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
            )
        return user_id
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
```

### Role-Based Access Control (RBAC)

```python
from enum import Enum

class Role(str, Enum):
    """User roles."""
    ADMIN = "admin"
    USER = "user"
    AGENT = "agent"
    READONLY = "readonly"

class Permission(str, Enum):
    """Permissions."""
    CREATE_AGENT = "create_agent"
    DELETE_AGENT = "delete_agent"
    SPAWN_AGENT = "spawn_agent"
    EXECUTE_TOOL = "execute_tool"

ROLE_PERMISSIONS = {
    Role.ADMIN: [
        Permission.CREATE_AGENT,
        Permission.DELETE_AGENT,
        Permission.SPAWN_AGENT,
        Permission.EXECUTE_TOOL,
    ],
    Role.USER: [
        Permission.CREATE_AGENT,
        Permission.SPAWN_AGENT,
        Permission.EXECUTE_TOOL,
    ],
    Role.READONLY: [],
}

def check_permission(user_role: Role, required_permission: Permission) -> bool:
    """Check if role has permission."""
    return required_permission in ROLE_PERMISSIONS.get(user_role, [])
```

## 🛡️ Code Execution Security

### Sandbox Configuration

```python
from agentic.tools.sandbox import Sandbox, SandboxConfig

# Production sandbox configuration
config = SandboxConfig(
    # Whitelist safe imports
    allowed_imports={
        "math",
        "json",
        "datetime",
        "collections",
    },

    # Resource limits
    max_execution_time=5.0,  # seconds
    max_memory_mb=128,       # megabytes

    # Allowed builtins
    allowed_builtins={
        "print", "len", "range", "enumerate",
        "str", "int", "float", "bool",
        "list", "dict", "set", "tuple",
    },

    # Restrictions
    allow_file_read=False,
    allow_file_write=False,
    allow_network=False,
)

sandbox = Sandbox(config)

# Execute untrusted code
try:
    result = await sandbox.execute_code("""
def calculate(x, y):
    return x + y

result = calculate(10, 20)
    """)
except SandboxViolation as e:
    print(f"Security violation: {e}")
```

### Input Validation

```python
from pydantic import BaseModel, validator, Field
import re

class AgentCreationRequest(BaseModel):
    """Validated agent creation request."""

    name: str = Field(..., min_length=1, max_length=100)
    agent_type: str = Field(..., min_length=1, max_length=50)

    @validator("name")
    def validate_name(cls, v):
        """Validate agent name."""
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError("Name must be alphanumeric")
        return v
```

### SQL Injection Prevention

```python
# ❌ VULNERABLE - DO NOT DO THIS
async def get_agent_unsafe(name: str):
    query = f"SELECT * FROM agents WHERE name = '{name}'"
    return await db.execute(query)

# ✅ SAFE - Use parameterized queries
async def get_agent_safe(name: str):
    query = "SELECT * FROM agents WHERE name = $1"
    return await db.fetch(query, name)
```

## 🌐 Network Security

### SSL/TLS Configuration

```python
# PostgreSQL with SSL
POSTGRES_URL = (
    f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
    f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
    f"?sslmode=require"
)

# Redis with TLS
redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    ssl=True,
    ssl_cert_reqs="required",
)

# HTTPS API server
import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8443,
        ssl_keyfile="/path/to/privkey.pem",
        ssl_certfile="/path/to/fullchain.pem",
    )
```

### Rate Limiting

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@router.post("/agents/create")
@limiter.limit("10/minute")
async def create_agent(request: Request, spec: AgentSpecification):
    """Create agent with rate limiting."""
    factory = get_agent_factory()
    agent = await factory.create_from_specification(spec)
    return {"agent_id": str(agent.agent_id)}
```

### CORS Configuration

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://yourdomain.com",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
```

## 🔒 Data Protection

### Encryption at Rest

```python
from cryptography.fernet import Fernet

class DataEncryption:
    """Encrypt sensitive data."""

    def __init__(self, encryption_key: str):
        self.cipher = Fernet(encryption_key.encode())

    def encrypt(self, data: str) -> str:
        """Encrypt data."""
        return self.cipher.encrypt(data.encode()).decode()

    def decrypt(self, encrypted: str) -> str:
        """Decrypt data."""
        return self.cipher.decrypt(encrypted.encode()).decode()
```

### Secure Logging

```python
class SecureLogger:
    """Logger that redacts sensitive data."""

    SENSITIVE_KEYS = {"password", "api_key", "secret", "token"}

    @classmethod
    def redact(cls, data: dict) -> dict:
        """Redact sensitive keys."""
        redacted = {}
        for key, value in data.items():
            if any(s in key.lower() for s in cls.SENSITIVE_KEYS):
                redacted[key] = "***REDACTED***"
            else:
                redacted[key] = value
        return redacted
```

## 🔑 Secrets Management

### HashiCorp Vault

```python
import hvac

class VaultSecretManager:
    """Manage secrets with Vault."""

    def __init__(self, vault_url: str, vault_token: str):
        self.client = hvac.Client(url=vault_url, token=vault_token)

    async def get_secret(self, path: str, key: str) -> str:
        """Retrieve secret."""
        response = self.client.secrets.kv.v2.read_secret_version(path=path)
        return response["data"]["data"][key]
```

### AWS Secrets Manager

```python
import boto3
import json

class AWSSecretManager:
    """Manage secrets with AWS."""

    def __init__(self, region: str):
        self.client = boto3.client("secretsmanager", region_name=region)

    async def get_secret(self, secret_name: str) -> dict:
        """Retrieve secret."""
        response = self.client.get_secret_value(SecretId=secret_name)
        return json.loads(response["SecretString"])
```

## 📊 Security Monitoring

### Audit Logging

```python
from enum import Enum
from datetime import datetime

class AuditAction(str, Enum):
    """Audit actions."""
    AGENT_CREATED = "agent_created"
    AGENT_DELETED = "agent_deleted"
    PERMISSION_DENIED = "permission_denied"

class AuditLogger:
    """Log security events."""

    async def log_event(
        self,
        action: AuditAction,
        user_id: str,
        details: dict,
        success: bool = True,
    ):
        """Log event."""
        await db.execute(
            """
            INSERT INTO audit_logs
            (timestamp, action, user_id, details, success)
            VALUES ($1, $2, $3, $4, $5)
            """,
            datetime.utcnow(),
            action,
            user_id,
            json.dumps(details),
            success,
        )
```

### Intrusion Detection

```python
from collections import defaultdict
from datetime import datetime, timedelta

class IntrusionDetector:
    """Detect suspicious activity."""

    def __init__(self):
        self.failed_logins = defaultdict(list)

    async def record_failed_login(self, ip_address: str):
        """Record failed login."""
        now = datetime.utcnow()
        self.failed_logins[ip_address].append(now)

        # Check for brute force
        recent = [
            t for t in self.failed_logins[ip_address]
            if now - t < timedelta(minutes=10)
        ]

        if len(recent) > 5:
            await self._block_ip(ip_address)

    async def _block_ip(self, ip_address: str):
        """Block malicious IP."""
        logging.critical(f"Blocking IP: {ip_address}")
```

## 📋 Security Checklist

### Development

- [ ] Input validation on all inputs
- [ ] Parameterized queries
- [ ] Secrets not hardcoded
- [ ] Error messages don't leak info
- [ ] Security headers configured
- [ ] Rate limiting enabled
- [ ] Audit logging implemented

### Deployment

- [ ] SSL/TLS enabled
- [ ] Firewall configured
- [ ] Strong passwords
- [ ] Secrets in vault
- [ ] Database access restricted
- [ ] Redis authentication required
- [ ] Monitoring configured

### Production

- [ ] DEBUG mode disabled
- [ ] Default passwords changed
- [ ] Logs reviewed regularly
- [ ] Security patches applied
- [ ] Incident response plan ready

## 🚨 Security Testing

```python
# tests/security/test_security.py

import pytest

@pytest.mark.asyncio
async def test_sandbox_prevents_file_access():
    """Test sandbox security."""
    sandbox = Sandbox()

    with pytest.raises(SandboxViolation):
        await sandbox.execute_code("open('/etc/passwd')")

@pytest.mark.asyncio
async def test_input_validation():
    """Test input validation."""
    with pytest.raises(ValueError):
        AgentCreationRequest(
            name="'; DROP TABLE agents; --",
            agent_type="worker",
        )
```

## 📖 Resources

- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [Python Security](https://python.readthedocs.io/en/stable/library/security_warnings.html)
- [NIST Framework](https://www.nist.gov/cyberframework)

## 📚 Related Documentation

- [Configuration](CONFIGURATION.md) - Secure configuration
- [Deployment](DEPLOYMENT.md) - Production security
- [Monitoring](MONITORING.md) - Security monitoring

---

**Security is everyone's responsibility.** Report vulnerabilities to security@example.com.
