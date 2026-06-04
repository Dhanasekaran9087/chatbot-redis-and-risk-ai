# 🚀 Deployment Guide

Production deployment guide for the Agentic AI Framework.

## 🎯 Deployment Options

### 1. Docker Compose (Recommended for Getting Started)

**Best for:**
- Development and staging
- Single-server deployments
- Quick prototyping

**Setup:**

```bash
# Clone repository
git clone https://github.com/yourusername/agentic_ai_framework.git
cd agentic_ai_framework

# Configure environment
cp .env.example .env
nano .env  # Edit with your settings

# Start all services
docker-compose up -d

# Check status
docker-compose ps

# View logs
docker-compose logs -f app
```

### 2. Kubernetes (Recommended for Production)

**Best for:**
- High-availability production
- Auto-scaling workloads
- Multi-region deployments

**Prerequisites:**
- Kubernetes cluster (GKE, EKS, AKS, or self-hosted)
- kubectl configured
- Helm 3.x installed

**Deploy:**

```bash
# Add Helm repository
helm repo add agentic https://charts.agentic-ai.io
helm repo update

# Install with defaults
helm install agentic-framework agentic/agentic-ai-framework

# Or with custom values
helm install agentic-framework agentic/agentic-ai-framework \
  -f values-production.yaml \
  --namespace agentic \
  --create-namespace
```

**Sample values-production.yaml:**

```yaml
replicaCount: 3

image:
  repository: your-registry/agentic-framework
  tag: "1.0.0"
  pullPolicy: IfNotPresent

resources:
  limits:
    cpu: 2000m
    memory: 4Gi
  requests:
    cpu: 1000m
    memory: 2Gi

autoscaling:
  enabled: true
  minReplicas: 3
  maxReplicas: 10
  targetCPUUtilizationPercentage: 70

postgresql:
  enabled: true
  auth:
    username: postgres
    password: <from-secret>
    database: agentic_framework
  primary:
    persistence:
      size: 100Gi
      storageClass: ssd
  replication:
    enabled: true
    readReplicas: 2

redis:
  enabled: true
  auth:
    password: <from-secret>
  master:
    persistence:
      size: 20Gi
  replica:
    replicaCount: 2
    persistence:
      size: 20Gi

neo4j:
  enabled: true
  auth:
    password: <from-secret>
  core:
    numberOfServers: 3
    persistentVolume:
      size: 50Gi

ingress:
  enabled: true
  className: nginx
  hosts:
    - host: api.agentic-ai.example.com
      paths:
        - path: /
          pathType: Prefix
  tls:
    - secretName: agentic-tls
      hosts:
        - api.agentic-ai.example.com

monitoring:
  prometheus:
    enabled: true
  grafana:
    enabled: true
  jaeger:
    enabled: true
```

### 3. Cloud Platform Specific

#### AWS

**Architecture:**
```
Application Load Balancer
    ↓
ECS Fargate Cluster (Auto-scaling)
    ↓
├─ RDS PostgreSQL (Multi-AZ)
├─ ElastiCache Redis (Cluster Mode)
├─ DocumentDB (Neo4j alternative)
└─ S3 (Checkpoints, Logs)
```

**Deploy with CDK:**

```python
# cdk/app.py
from aws_cdk import (
    aws_ecs as ecs,
    aws_rds as rds,
    aws_elasticache as elasticache,
    aws_ec2 as ec2,
    core
)

class AgenticStack(core.Stack):
    def __init__(self, scope: core.Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)
        
        # VPC
        vpc = ec2.Vpc(self, "AgenticVPC", max_azs=3)
        
        # RDS PostgreSQL
        db = rds.DatabaseCluster(self, "Database",
            engine=rds.DatabaseClusterEngine.aurora_postgres(
                version=rds.AuroraPostgresEngineVersion.VER_15_2
            ),
            instances=3,
            instance_props=ec2.InstanceProps(
                vpc=vpc,
                instance_type=ec2.InstanceType.of(
                    ec2.InstanceClass.BURSTABLE3,
                    ec2.InstanceSize.LARGE
                )
            )
        )
        
        # ElastiCache Redis
        redis = elasticache.CfnCacheCluster(self, "Redis",
            cache_node_type="cache.r6g.large",
            engine="redis",
            num_cache_nodes=3,
            vpc_security_group_ids=[sg.security_group_id]
        )
        
        # ECS Fargate
        cluster = ecs.Cluster(self, "Cluster", vpc=vpc)
        task_def = ecs.FargateTaskDefinition(self, "TaskDef",
            cpu=2048,
            memory_limit_mib=4096
        )
        
        # Add container
        container = task_def.add_container("App",
            image=ecs.ContainerImage.from_registry(
                "your-registry/agentic-framework:latest"
            ),
            environment={
                "POSTGRES_HOST": db.cluster_endpoint.hostname,
                "REDIS_HOST": redis.attr_redis_endpoint_address
            },
            logging=ecs.LogDrivers.aws_logs(stream_prefix="agentic")
        )
        
        # Create service with auto-scaling
        service = ecs.FargateService(self, "Service",
            cluster=cluster,
            task_definition=task_def,
            desired_count=3
        )
        
        scaling = service.auto_scale_task_count(max_capacity=10)
        scaling.scale_on_cpu_utilization("CpuScaling",
            target_utilization_percent=70
        )
```

#### Google Cloud Platform

**Architecture:**
```
Cloud Load Balancing
    ↓
GKE Autopilot Cluster
    ↓
├─ Cloud SQL PostgreSQL (HA)
├─ Memorystore Redis
├─ Vertex AI (LLM)
└─ Cloud Storage (Checkpoints)
```

**Deploy:**

```bash
# Create GKE cluster
gcloud container clusters create agentic-cluster \
  --region us-central1 \
  --enable-autoscaling \
  --min-nodes 3 \
  --max-nodes 10 \
  --machine-type n2-standard-4

# Create Cloud SQL instance
gcloud sql instances create agentic-postgres \
  --database-version=POSTGRES_15 \
  --tier=db-n1-highmem-4 \
  --region=us-central1 \
  --availability-type=REGIONAL

# Create Memorystore Redis
gcloud redis instances create agentic-redis \
  --size=5 \
  --region=us-central1 \
  --tier=standard

# Deploy application
kubectl apply -f k8s/
```

#### Azure

**Architecture:**
```
Azure Front Door
    ↓
AKS Cluster
    ↓
├─ Azure Database for PostgreSQL (Flexible Server)
├─ Azure Cache for Redis (Enterprise)
├─ Azure OpenAI Service
└─ Azure Blob Storage
```

## 🔧 Production Configuration

### Environment Variables

**Critical Production Settings:**

```bash
# Never use debug mode in production!
DEBUG=false
ENVIRONMENT=production
LOG_LEVEL=WARNING

# Strong secret key (generate with: openssl rand -hex 32)
SECRET_KEY=<64-character-hex-string>

# Database with connection pooling
POSTGRES_HOST=db.prod.agentic.internal
POSTGRES_PORT=5432
POSTGRES_USER=agentic_app
POSTGRES_PASSWORD=<from-secret-manager>
POSTGRES_DB=agentic_production
POSTGRES_POOL_SIZE=20
POSTGRES_MAX_OVERFLOW=10

# Redis with authentication and SSL
REDIS_HOST=redis.prod.agentic.internal
REDIS_PORT=6379
REDIS_PASSWORD=<from-secret-manager>
REDIS_SSL=true
REDIS_SSL_CERT_REQS=required

# Enable production features
ENABLE_TRACING=true
ENABLE_METRICS=true
ENABLE_RATE_LIMITING=true
AUTO_CHECKPOINT_ENABLED=true

# Resource limits
MAX_TOTAL_AGENTS=5000
MAX_AGENTS_PER_PARENT=100
MAX_HIERARCHY_DEPTH=10
```

### Database Setup

**PostgreSQL Production Configuration:**

```sql
-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Create application user
CREATE USER agentic_app WITH PASSWORD '<strong-password>';

-- Create database
CREATE DATABASE agentic_production OWNER agentic_app;

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE agentic_production TO agentic_app;

-- Configure connection pooling (postgresql.conf)
max_connections = 200
shared_buffers = 4GB
effective_cache_size = 12GB
maintenance_work_mem = 1GB
checkpoint_completion_target = 0.9
wal_buffers = 16MB
default_statistics_target = 100
random_page_cost = 1.1
effective_io_concurrency = 200
work_mem = 10MB
min_wal_size = 2GB
max_wal_size = 8GB

-- Enable replication
wal_level = replica
max_wal_senders = 10
max_replication_slots = 10
```

**Redis Production Configuration:**

```bash
# redis.conf
bind 0.0.0.0
port 6379
requirepass <strong-password>

# Persistence
save 900 1
save 300 10
save 60 10000
appendonly yes
appendfsync everysec

# Memory
maxmemory 8gb
maxmemory-policy allkeys-lru

# Replication
replica-read-only yes
repl-diskless-sync yes
```

## 🔒 Security Hardening

### 1. Network Security

```bash
# Firewall rules (iptables example)
# Allow only necessary ports
iptables -A INPUT -p tcp --dport 8000 -j ACCEPT  # API
iptables -A INPUT -p tcp --dport 9090 -j ACCEPT  # Metrics
iptables -A INPUT -p tcp --dport 22 -j ACCEPT    # SSH
iptables -A INPUT -j DROP  # Drop all other traffic

# Or use cloud security groups
# AWS Security Group rules:
# - Inbound: 443 (HTTPS) from 0.0.0.0/0
# - Inbound: 5432 (PostgreSQL) from app security group only
# - Inbound: 6379 (Redis) from app security group only
# - Outbound: All traffic
```

### 2. SSL/TLS Configuration

```python
# SSL for PostgreSQL
POSTGRES_SSLMODE=require
POSTGRES_SSLROOTCERT=/path/to/root.crt

# SSL for Redis
REDIS_SSL=true
REDIS_SSL_CERT_REQS=required
REDIS_SSL_CA_CERTS=/path/to/ca-bundle.crt
```

### 3. Secrets Management

**Using HashiCorp Vault:**

```python
import hvac

# Connect to Vault
client = hvac.Client(url='https://vault.example.com')
client.token = os.environ['VAULT_TOKEN']

# Read secrets
secrets = client.secrets.kv.v2.read_secret_version(
    path='agentic/production'
)

postgres_password = secrets['data']['data']['postgres_password']
redis_password = secrets['data']['data']['redis_password']
```

**Using AWS Secrets Manager:**

```python
import boto3

client = boto3.client('secretsmanager')
response = client.get_secret_value(SecretId='agentic/production')
secrets = json.loads(response['SecretString'])
```

## 📊 Monitoring & Observability

### Prometheus Metrics

```yaml
# prometheus.yml
scrape_configs:
  - job_name: 'agentic-framework'
    static_configs:
      - targets: ['app:9090']
    scrape_interval: 15s
```

### Grafana Dashboards

Import pre-built dashboards:

```bash
# Install Grafana dashboard
curl https://grafana.com/api/dashboards/12345/revisions/1/download | \
  kubectl create configmap agentic-dashboard --from-file=-
```

### Alerting Rules

```yaml
# alerts.yml
groups:
  - name: agentic
    rules:
      - alert: HighErrorRate
        expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.05
        for: 5m
        annotations:
          summary: "High error rate detected"
          
      - alert: DatabaseConnectionPoolExhausted
        expr: postgres_connections_active > 180
        for: 2m
        annotations:
          summary: "PostgreSQL connection pool nearly exhausted"
```

## 🔄 CI/CD Pipeline

### GitHub Actions Example

```yaml
# .github/workflows/deploy.yml
name: Deploy to Production

on:
  push:
    branches: [ main ]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Run tests
        run: |
          pip install -r requirements.txt
          pytest -v
          
  build:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Build Docker image
        run: |
          docker build -t ${{ secrets.REGISTRY }}/agentic:${{ github.sha }} .
          docker push ${{ secrets.REGISTRY }}/agentic:${{ github.sha }}
          
  deploy:
    needs: build
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to Kubernetes
        run: |
          kubectl set image deployment/agentic \
            app=${{ secrets.REGISTRY }}/agentic:${{ github.sha }}
          kubectl rollout status deployment/agentic
```

## 📈 Scaling Considerations

### Horizontal Scaling

- **API servers**: 3-10 instances behind load balancer
- **Worker agents**: Scale based on queue depth
- **Database**: Read replicas for heavy read workloads

### Vertical Scaling

- **CPU**: 2-4 cores per API instance
- **Memory**: 4-8 GB per instance
- **PostgreSQL**: 16-32 GB RAM, SSD storage
- **Redis**: 8-16 GB RAM

### Auto-scaling Rules

```yaml
# Kubernetes HPA
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: agentic-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: agentic
  minReplicas: 3
  maxReplicas: 20
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
```

## 🛠️ Maintenance

### Database Backups

```bash
# Automated PostgreSQL backups
pg_dump -h $POSTGRES_HOST -U $POSTGRES_USER \
  -F custom -f backup_$(date +%Y%m%d_%H%M%S).dump \
  $POSTGRES_DB

# Restore
pg_restore -h $POSTGRES_HOST -U $POSTGRES_USER \
  -d $POSTGRES_DB backup.dump
```

### Zero-Downtime Deployments

```bash
# Blue-green deployment
kubectl apply -f deployment-green.yaml
kubectl wait --for=condition=ready pod -l version=green
kubectl patch service agentic -p '{"spec":{"selector":{"version":"green"}}}'
kubectl delete -f deployment-blue.yaml
```

## 📚 Related Documentation

- [Configuration](CONFIGURATION.md) - Configuration reference
- [Security](SECURITY.md) - Security best practices
- [Monitoring](MONITORING.md) - Observability guide
- [Troubleshooting](TROUBLESHOOTING.md) - Common issues

---

**Ready to deploy?** Start with [Configuration](CONFIGURATION.md) to set up your environment.
