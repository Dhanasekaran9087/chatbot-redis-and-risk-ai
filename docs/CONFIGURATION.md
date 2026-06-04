# ⚙️ Configuration Guide

Complete configuration reference for the Agentic AI Framework.

## 📁 Configuration Files

### .env File

The framework uses environment variables for configuration. Create a `.env` file in the project root:

```bash
cp .env.example .env
```

### Environment Variables Reference

#### Application Settings

```bash
# Environment type
ENVIRONMENT=development  # development | staging | production | test

# Debug mode (disable in production!)
DEBUG=true

# Logging level
LOG_LEVEL=INFO  # DEBUG | INFO | WARNING | ERROR | CRITICAL

# Application name
APP_NAME=agentic-ai-framework

# API server configuration
API_HOST=0.0.0.0
API_PORT=8000
API_WORKERS=4
```

#### Security Configuration

```bash
# Secret key for JWT and encryption (CHANGE IN PRODUCTION!)
SECRET_KEY=your-secret-key-here-change-in-production

# JWT configuration
JWT_ALGORITHM=HS256
JWT_EXPIRATION_MINUTES=60

# Encryption (optional)
ENCRYPTION_KEY=your-32-byte-encryption-key

# HashiCorp Vault (optional, for secret management)
VAULT_URL=http://localhost:8200
VAULT_TOKEN=your-vault-token
```

## 🗄️ Database Configuration

### PostgreSQL

PostgreSQL is used for:
- **Persistent storage** of agent checkpoints
- **State history** and versioning
- **Audit logs** and event tracking
- **Agent metadata** storage

```bash
# PostgreSQL connection
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your-secure-password
POSTGRES_DB=agentic_framework
```

**Why PostgreSQL?**
- ACID transactions for reliable state storage
- JSON support for flexible schema
- Advanced indexing for fast queries
- Point-in-time recovery
- Strong consistency guarantees

**Setup:**

```bash
# Using Docker
docker run --name postgres-agentic \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=agentic_framework \
  -p 5432:5432 \
  -d postgres:15

# Or install locally (Ubuntu/Debian)
sudo apt-get install postgresql-15
sudo -u postgres createdb agentic_framework
```

**Initialize Schema:**

```sql
-- Connect to database
psql -U postgres -d agentic_framework

-- Create tables (automatically created on first run)
-- Or manually:
CREATE TABLE checkpoints (
    checkpoint_id TEXT PRIMARY KEY,
    agent_id UUID NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    state_data JSONB NOT NULL,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    size_bytes INTEGER NOT NULL DEFAULT 0,
    tags TEXT[] DEFAULT ARRAY[]::TEXT[]
);

CREATE INDEX idx_checkpoints_agent_id ON checkpoints(agent_id);
CREATE INDEX idx_checkpoints_created_at ON checkpoints(created_at);

-- Create audit log table
CREATE TABLE audit_logs (
    id SERIAL PRIMARY KEY,
    agent_id UUID NOT NULL,
    action TEXT NOT NULL,
    details JSONB,
    timestamp TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_agent_id ON audit_logs(agent_id);
CREATE INDEX idx_audit_logs_timestamp ON audit_logs(timestamp);
```

### Redis

Redis is used for:
- **Message queue** for agent communication
- **Caching** frequently accessed data
- **Session storage** for API sessions
- **Pub/Sub** for real-time events
- **Rate limiting** for API calls
- **Distributed locks** for coordination

```bash
# Redis connection
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=your-redis-password  # Optional but recommended
```

**Why Redis?**
- In-memory speed for high-performance operations
- Pub/Sub for real-time messaging
- TTL support for automatic expiration
- Atomic operations for counters/locks
- Persistence options for durability

**Setup:**

```bash
# Using Docker
docker run --name redis-agentic \
  -p 6379:6379 \
  -d redis:7 \
  redis-server --requirepass your-redis-password

# Or install locally (Ubuntu/Debian)
sudo apt-get install redis-server
sudo systemctl start redis-server

# Configure password
sudo nano /etc/redis/redis.conf
# Add: requirepass your-redis-password
sudo systemctl restart redis-server
```

**Redis Key Naming Convention:**

```
agentic:checkpoint:{agent_id}:{checkpoint_id}
agentic:cache:memory:{query_hash}
agentic:queue:messages:{agent_id}
agentic:lock:spawn:{parent_id}
agentic:session:{session_id}
agentic:ratelimit:{api_key}:{endpoint}
```

### Neo4j (Knowledge Graph)

Neo4j is used for:
- **Knowledge graphs** and entity relationships
- **Semantic memory** storage
- **Agent interaction patterns**
- **Capability discovery**

```bash
# Neo4j connection
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-neo4j-password
```

**Setup:**

```bash
# Using Docker
docker run --name neo4j-agentic \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/your-neo4j-password \
  -d neo4j:5

# Access browser UI at http://localhost:7474
```

### Vector Stores

For semantic search and RAG (Retrieval-Augmented Generation):

```bash
# Choose your vector store
VECTOR_STORE_TYPE=chroma  # chroma | qdrant | pinecone | weaviate

# Local vector store path
VECTOR_STORE_PATH=./data/vector_store

# Qdrant (if using)
QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=your-qdrant-api-key

# Pinecone (if using)
PINECONE_API_KEY=your-pinecone-api-key
PINECONE_ENVIRONMENT=us-west1-gcp

# Weaviate (if using)
WEAVIATE_URL=http://localhost:8080
WEAVIATE_API_KEY=your-weaviate-api-key
```

## 🤖 LLM Configuration

```bash
# Primary LLM provider
DEFAULT_LLM_PROVIDER=openai  # openai | anthropic | azure | local

# OpenAI
OPENAI_API_KEY=sk-your-openai-api-key
OPENAI_ORG_ID=org-your-org-id  # Optional
DEFAULT_MODEL=gpt-4-turbo-preview

# Anthropic Claude
ANTHROPIC_API_KEY=sk-ant-your-anthropic-key
ANTHROPIC_MODEL=claude-3-opus-20240229

# Azure OpenAI
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_API_KEY=your-azure-key
AZURE_OPENAI_DEPLOYMENT=gpt-4

# Local models (Ollama, LM Studio)
LOCAL_MODEL_ENDPOINT=http://localhost:11434
LOCAL_MODEL_NAME=llama2
```

## 📊 Observability Configuration

```bash
# Enable tracing (OpenTelemetry)
ENABLE_TRACING=true
OTLP_ENDPOINT=http://localhost:4317

# Enable metrics (Prometheus)
ENABLE_METRICS=true
PROMETHEUS_PORT=9090

# Jaeger (distributed tracing)
JAEGER_HOST=localhost
JAEGER_PORT=6831

# Logging
LOG_FORMAT=json  # json | text
LOG_FILE=./logs/app.log
```

**Observability Stack Setup:**

```bash
# Prometheus
docker run -d --name prometheus \
  -p 9090:9090 \
  -v $(pwd)/config/prometheus.yml:/etc/prometheus/prometheus.yml \
  prom/prometheus

# Jaeger (all-in-one)
docker run -d --name jaeger \
  -p 6831:6831/udp \
  -p 16686:16686 \
  jaegertracing/all-in-one:latest

# Grafana
docker run -d --name grafana \
  -p 3000:3000 \
  grafana/grafana
```

## 🎛️ Feature Flags

```bash
# Enable knowledge graph integration
ENABLE_KNOWLEDGE_GRAPH=true

# Enable time-travel debugging
TIME_TRAVEL_ENABLED=true

# Enable agent sandboxing
ENABLE_SANDBOX=true

# Enable distributed tracing
ENABLE_DISTRIBUTED_TRACING=true

# Enable automatic checkpointing
AUTO_CHECKPOINT_ENABLED=true
AUTO_CHECKPOINT_INTERVAL_SECONDS=300

# Enable rate limiting
ENABLE_RATE_LIMITING=true
RATE_LIMIT_REQUESTS_PER_MINUTE=60
```

## 🔧 Advanced Configuration

### Agent Lifecycle Limits

```bash
# Maximum total agents
MAX_TOTAL_AGENTS=1000

# Maximum agents per parent
MAX_AGENTS_PER_PARENT=50

# Maximum hierarchy depth
MAX_HIERARCHY_DEPTH=5

# Default agent TTL (seconds)
DEFAULT_AGENT_TTL_SECONDS=3600
```

### Memory Configuration

```bash
# Episodic memory retention (days)
EPISODIC_MEMORY_RETENTION_DAYS=30

# Semantic memory consolidation threshold
SEMANTIC_MEMORY_CONSOLIDATION_THRESHOLD=0.8

# Working memory capacity
WORKING_MEMORY_CAPACITY=100

# Shared memory cache size
SHARED_MEMORY_CACHE_SIZE=1000
```

### Communication Configuration

```bash
# Message broker settings
MESSAGE_BROKER_TYPE=redis  # memory | redis | rabbitmq

# Message TTL (seconds)
DEFAULT_MESSAGE_TTL_SECONDS=300

# Maximum retries for message delivery
MAX_MESSAGE_RETRIES=3

# Message queue size per agent
MESSAGE_QUEUE_SIZE=1000
```

## 📝 Configuration in Code

### Using Settings

```python
from config.settings import Settings

# Load settings from environment
settings = Settings()

# Access configuration
print(settings.postgres_url)
print(settings.redis_url)
print(settings.environment)

# Use in your code
if settings.enable_tracing:
    initialize_tracing(settings.otlp_endpoint)
```

### Environment-Specific Configurations

Create separate .env files:

```bash
.env.development
.env.staging
.env.production
```

Load based on environment:

```python
import os
from dotenv import load_dotenv

env = os.getenv("ENVIRONMENT", "development")
load_dotenv(f".env.{env}")
```

## 🐳 Docker Compose Setup

Complete stack with all dependencies:

```yaml
# docker-compose.yml
version: '3.8'

services:
  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: agentic_framework
      POSTGRES_PASSWORD: postgres
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7
    command: redis-server --requirepass redis_password
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

  neo4j:
    image: neo4j:5
    environment:
      NEO4J_AUTH: neo4j/neo4j_password
    ports:
      - "7474:7474"
      - "7687:7687"
    volumes:
      - neo4j_data:/data

  prometheus:
    image: prom/prometheus
    ports:
      - "9090:9090"
    volumes:
      - ./config/prometheus.yml:/etc/prometheus/prometheus.yml
      - prometheus_data:/prometheus

  jaeger:
    image: jaegertracing/all-in-one:latest
    ports:
      - "6831:6831/udp"
      - "16686:16686"

volumes:
  postgres_data:
  redis_data:
  neo4j_data:
  prometheus_data:
```

Start the stack:

```bash
docker-compose up -d
```

## 🔐 Security Best Practices

1. **Never commit .env files** to version control
2. **Use strong passwords** for all databases
3. **Enable SSL/TLS** for production databases
4. **Use secrets management** (Vault, AWS Secrets Manager)
5. **Rotate credentials** regularly
6. **Limit network access** using firewalls
7. **Enable audit logging** for compliance

## 📚 Related Documentation

- [Deployment Guide](DEPLOYMENT.md) - Production deployment
- [Security Guide](SECURITY.md) - Security best practices
- [Monitoring Guide](MONITORING.md) - Observability setup
- [Troubleshooting](TROUBLESHOOTING.md) - Common issues

---

**Questions?** See [Troubleshooting](TROUBLESHOOTING.md) or [Getting Started](GETTING_STARTED.md).
