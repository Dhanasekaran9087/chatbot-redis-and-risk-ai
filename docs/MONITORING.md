# 📊 Monitoring & Observability

Comprehensive observability guide for the Agentic AI Framework.

## Table of Contents

- [Overview](#overview)
- [Metrics with Prometheus](#metrics-with-prometheus)
- [Distributed Tracing](#distributed-tracing)
- [Structured Logging](#structured-logging)
- [Dashboards with Grafana](#dashboards-with-grafana)
- [Alerting](#alerting)
- [Performance Monitoring](#performance-monitoring)

## 🎯 Overview

The framework provides three pillars of observability:

1. **Metrics**: Quantitative measurements (Prometheus)
2. **Traces**: Request flow tracking (OpenTelemetry/Jaeger)
3. **Logs**: Event records (Structured JSON logging)

```
┌────────────────┐
│  Application   │
└───────┬────────┘
        │
        ├──────► Metrics (Prometheus)
        ├──────► Traces (Jaeger)
        └──────► Logs (JSON)
               │
               ▼
        ┌──────────────┐
        │   Grafana    │  ← Visualization
        └──────────────┘
               │
               ▼
        ┌──────────────┐
        │  Alertmanager│  ← Alerts
        └──────────────┘
```

## 📈 Metrics with Prometheus

### Setup Prometheus

**Install Prometheus:**

```bash
# Using Docker
docker run -d \
  --name prometheus \
  -p 9090:9090 \
  -v $(pwd)/prometheus.yml:/etc/prometheus/prometheus.yml \
  prom/prometheus
```

**prometheus.yml Configuration:**

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'agentic-framework'
    static_configs:
      - targets: ['localhost:8000']
    metrics_path: '/metrics'
    scrape_interval: 10s
```

### Implementing Metrics

```python
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from fastapi import Response

# Define metrics
agent_operations = Counter(
    'agent_operations_total',
    'Total agent operations',
    ['operation', 'agent_type', 'status']
)

agent_execution_time = Histogram(
    'agent_execution_seconds',
    'Agent execution time',
    ['agent_type'],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
)

active_agents = Gauge(
    'active_agents',
    'Number of active agents',
    ['agent_type']
)

message_queue_depth = Gauge(
    'message_queue_depth',
    'Message queue depth',
    ['agent_id']
)

# Instrument code
class MonitoredAgent(BaseAgent):
    """Agent with metrics."""

    async def execute(self, input_data):
        """Execute with metrics."""
        # Increment operation counter
        agent_operations.labels(
            operation='execute',
            agent_type=self.agent_type,
            status='started'
        ).inc()

        # Track execution time
        start_time = time.time()

        try:
            result = await super().execute(input_data)

            # Success metric
            agent_operations.labels(
                operation='execute',
                agent_type=self.agent_type,
                status='success'
            ).inc()

            return result

        except Exception as e:
            # Error metric
            agent_operations.labels(
                operation='execute',
                agent_type=self.agent_type,
                status='error'
            ).inc()
            raise

        finally:
            # Record execution time
            duration = time.time() - start_time
            agent_execution_time.labels(
                agent_type=self.agent_type
            ).observe(duration)

# Expose metrics endpoint
from fastapi import APIRouter

metrics_router = APIRouter()

@metrics_router.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type="text/plain"
    )

app.include_router(metrics_router)
```

### Key Metrics to Track

**Agent Metrics:**

- `agent_operations_total{operation, agent_type, status}` - Operation counts
- `agent_execution_seconds{agent_type}` - Execution duration
- `active_agents{agent_type}` - Currently active agents
- `agent_spawns_total{parent_type, child_type}` - Agent spawning
- `agent_errors_total{agent_type, error_type}` - Error counts

**Communication Metrics:**

- `messages_sent_total{message_type, priority}` - Messages sent
- `messages_received_total{agent_type}` - Messages received
- `message_delivery_seconds{delivery_mode}` - Delivery time
- `message_queue_depth{agent_id}` - Queue depth

**Memory Metrics:**

- `memory_operations_total{memory_type, operation}` - Memory ops
- `memory_retrieval_seconds{memory_type}` - Retrieval time
- `memory_entries_total{agent_id, memory_type}` - Entry counts

**System Metrics:**

- `http_requests_total{method, endpoint, status}` - HTTP requests
- `http_request_duration_seconds{method, endpoint}` - Request duration
- `database_connections_active` - Active DB connections
- `redis_connections_active` - Active Redis connections

## 🔍 Distributed Tracing

### Setup OpenTelemetry + Jaeger

**Install Jaeger:**

```bash
docker run -d \
  --name jaeger \
  -p 6831:6831/udp \
  -p 16686:16686 \
  jaegertracing/all-in-one:latest

# Access UI at http://localhost:16686
```

### Implementing Tracing

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.jaeger.thrift import JaegerExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

# Initialize tracer
trace.set_tracer_provider(TracerProvider())
tracer = trace.get_tracer(__name__)

# Configure Jaeger exporter
jaeger_exporter = JaegerExporter(
    agent_host_name="localhost",
    agent_port=6831,
)

span_processor = BatchSpanProcessor(jaeger_exporter)
trace.get_tracer_provider().add_span_processor(span_processor)

# Instrument FastAPI
FastAPIInstrumentor.instrument_app(app)

# Add tracing to agents
class TracedAgent(BaseAgent):
    """Agent with distributed tracing."""

    async def execute(self, input_data):
        """Execute with tracing."""
        with tracer.start_as_current_span("agent.execute") as span:
            # Add attributes
            span.set_attribute("agent.id", str(self.agent_id))
            span.set_attribute("agent.type", self.agent_type)
            span.set_attribute("input.size", len(str(input_data)))

            try:
                result = await super().execute(input_data)

                span.set_attribute("status", "success")
                span.set_attribute("output.size", len(str(result)))

                return result

            except Exception as e:
                span.set_attribute("status", "error")
                span.set_attribute("error.type", type(e).__name__)
                span.set_attribute("error.message", str(e))
                raise

# Trace message passing
async def send_traced_message(message: A2AMessage):
    """Send message with trace context."""
    with tracer.start_as_current_span("message.send") as span:
        span.set_attribute("message.type", message.message_type)
        span.set_attribute("message.priority", message.metadata.priority)
        span.set_attribute("sender.id", str(message.sender.id))
        span.set_attribute("recipient.id", str(message.recipient.id))

        # Propagate trace context in message metadata
        ctx = trace.get_current_span().get_span_context()
        message.metadata.trace_id = f"{ctx.trace_id:032x}"
        message.metadata.span_id = f"{ctx.span_id:016x}"

        await message_bus.send_message(message)
```

### Trace Context Propagation

```python
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

propagator = TraceContextTextMapPropagator()

# In sender
carrier = {}
propagator.inject(carrier)
message.metadata.trace_context = carrier

# In receiver
ctx = propagator.extract(carrier=message.metadata.trace_context)
with tracer.start_as_current_span("message.process", context=ctx):
    await process_message(message)
```

## 📝 Structured Logging

### Configuration

```python
import logging
import json
from datetime import datetime
from typing import Any, Dict

class JSONFormatter(logging.Formatter):
    """Format logs as JSON."""

    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON."""
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Add extra fields
        if hasattr(record, "agent_id"):
            log_data["agent_id"] = record.agent_id
        if hasattr(record, "user_id"):
            log_data["user_id"] = record.user_id
        if hasattr(record, "trace_id"):
            log_data["trace_id"] = record.trace_id

        # Add exception info
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/app.log"),
    ]
)

# Set JSON formatter
for handler in logging.root.handlers:
    handler.setFormatter(JSONFormatter())

logger = logging.getLogger(__name__)
```

### Contextual Logging

```python
from contextvars import ContextVar

# Context variables for request tracking
request_id_var: ContextVar[str] = ContextVar("request_id", default=None)
agent_id_var: ContextVar[str] = ContextVar("agent_id", default=None)

class ContextualLogger:
    """Logger with context."""

    def __init__(self, name: str):
        self.logger = logging.getLogger(name)

    def _add_context(self, extra: Dict[str, Any]) -> Dict[str, Any]:
        """Add contextual information."""
        context = extra or {}

        if request_id := request_id_var.get():
            context["request_id"] = request_id
        if agent_id := agent_id_var.get():
            context["agent_id"] = agent_id

        # Add trace context
        span = trace.get_current_span()
        if span.is_recording():
            ctx = span.get_span_context()
            context["trace_id"] = f"{ctx.trace_id:032x}"
            context["span_id"] = f"{ctx.span_id:016x}"

        return context

    def info(self, message: str, **kwargs):
        """Log info with context."""
        extra = self._add_context(kwargs)
        self.logger.info(message, extra=extra)

    def error(self, message: str, **kwargs):
        """Log error with context."""
        extra = self._add_context(kwargs)
        self.logger.error(message, extra=extra, exc_info=True)

# Usage
logger = ContextualLogger(__name__)

async def process_request(agent_id: UUID, request_data: dict):
    """Process request with contextual logging."""
    # Set context
    agent_id_var.set(str(agent_id))

    logger.info(
        "Processing request",
        request_size=len(str(request_data))
    )

    try:
        result = await agent.execute(request_data)
        logger.info("Request completed successfully")
        return result
    except Exception as e:
        logger.error(
            "Request failed",
            error_type=type(e).__name__
        )
        raise
```

## 📊 Dashboards with Grafana

### Setup Grafana

```bash
docker run -d \
  --name grafana \
  -p 3000:3000 \
  -e "GF_SECURITY_ADMIN_PASSWORD=admin" \
  grafana/grafana

# Access at http://localhost:3000
# Default credentials: admin/admin
```

### Add Prometheus Data Source

1. Go to Configuration > Data Sources
2. Add Prometheus
3. URL: `http://prometheus:9090`
4. Save & Test

### Example Dashboard Queries

**Agent Activity:**

```promql
# Active agents by type
sum(active_agents) by (agent_type)

# Agent execution rate
rate(agent_operations_total{status="success"}[5m])

# Average execution time
rate(agent_execution_seconds_sum[5m]) /
rate(agent_execution_seconds_count[5m])

# Error rate
rate(agent_operations_total{status="error"}[5m]) /
rate(agent_operations_total[5m])
```

**Message Throughput:**

```promql
# Messages per second
rate(messages_sent_total[1m])

# Message queue depth
message_queue_depth

# Average delivery time
rate(message_delivery_seconds_sum[5m]) /
rate(message_delivery_seconds_count[5m])
```

**System Health:**

```promql
# HTTP request rate
rate(http_requests_total[5m])

# HTTP error rate
rate(http_requests_total{status=~"5.."}[5m])

# Database connections
database_connections_active

# Memory usage
process_resident_memory_bytes / 1024 / 1024
```

### Dashboard JSON Export

```json
{
  "dashboard": {
    "title": "Agentic Framework Overview",
    "panels": [
      {
        "title": "Active Agents",
        "targets": [
          {
            "expr": "sum(active_agents) by (agent_type)"
          }
        ],
        "type": "graph"
      },
      {
        "title": "Message Throughput",
        "targets": [
          {
            "expr": "rate(messages_sent_total[1m])"
          }
        ],
        "type": "graph"
      }
    ]
  }
}
```

## 🚨 Alerting

### Prometheus Alert Rules

**alerts.yml:**

```yaml
groups:
  - name: agentic_framework
    interval: 30s
    rules:
      # High error rate
      - alert: HighErrorRate
        expr: |
          rate(agent_operations_total{status="error"}[5m]) /
          rate(agent_operations_total[5m]) > 0.05
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High agent error rate (> 5%)"
          description: "Error rate is {{ $value | humanizePercentage }}"

      # Slow agent execution
      - alert: SlowAgentExecution
        expr: |
          rate(agent_execution_seconds_sum[5m]) /
          rate(agent_execution_seconds_count[5m]) > 10
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Slow agent execution (> 10s average)"

      # High message queue depth
      - alert: HighMessageQueueDepth
        expr: message_queue_depth > 1000
        for: 2m
        labels:
          severity: warning
        annotations:
          summary: "High message queue depth (> 1000)"

      # Database connection pool exhausted
      - alert: DatabasePoolExhausted
        expr: database_connections_active > 180
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "Database connection pool near exhaustion"

      # Service down
      - alert: ServiceDown
        expr: up == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "Service is down"
```

### Alertmanager Configuration

**alertmanager.yml:**

```yaml
global:
  resolve_timeout: 5m

route:
  group_by: ['alertname', 'severity']
  group_wait: 10s
  group_interval: 10s
  repeat_interval: 12h
  receiver: 'team-notifications'

receivers:
  - name: 'team-notifications'
    email_configs:
      - to: 'team@example.com'
        from: 'alerts@example.com'
        smarthost: 'smtp.example.com:587'
        auth_username: 'alerts@example.com'
        auth_password: 'password'

    slack_configs:
      - api_url: 'https://hooks.slack.com/services/xxx'
        channel: '#alerts'
        title: '{{ .GroupLabels.alertname }}'
        text: '{{ range .Alerts }}{{ .Annotations.summary }}\n{{ end }}'

    pagerduty_configs:
      - service_key: 'your-pagerduty-key'
```

## ⚡ Performance Monitoring

### Application Performance Monitoring (APM)

```python
import time
from functools import wraps

class PerformanceMonitor:
    """Monitor application performance."""

    def __init__(self):
        self.metrics = {}

    def track_performance(self, operation: str):
        """Decorator to track performance."""
        def decorator(func):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                start_time = time.time()

                try:
                    result = await func(*args, **kwargs)
                    status = "success"
                    return result
                except Exception as e:
                    status = "error"
                    raise
                finally:
                    duration = time.time() - start_time

                    # Record metric
                    agent_execution_time.labels(
                        agent_type=operation
                    ).observe(duration)

                    # Log if slow
                    if duration > 5.0:
                        logger.warning(
                            f"Slow operation: {operation}",
                            duration=duration,
                            status=status
                        )

            return wrapper
        return decorator

# Usage
perf_monitor = PerformanceMonitor()

@perf_monitor.track_performance("data_analysis")
async def analyze_data(data: dict):
    """Analyze data with performance tracking."""
    # Your logic here
    return {"status": "analyzed"}
```

### Health Checks

```python
from fastapi import APIRouter

health_router = APIRouter()

@health_router.get("/health")
async def health_check():
    """Basic health check."""
    return {"status": "healthy"}

@health_router.get("/health/ready")
async def readiness_check():
    """Readiness check."""
    checks = {
        "database": await check_database(),
        "redis": await check_redis(),
        "lifecycle_manager": await check_lifecycle_manager(),
    }

    all_ready = all(checks.values())

    return {
        "status": "ready" if all_ready else "not_ready",
        "checks": checks,
    }

@health_router.get("/health/live")
async def liveness_check():
    """Liveness check."""
    # Simple check - is the application responding?
    return {"status": "alive"}

async def check_database() -> bool:
    """Check database connectivity."""
    try:
        await db.execute("SELECT 1")
        return True
    except Exception:
        return False

async def check_redis() -> bool:
    """Check Redis connectivity."""
    try:
        await redis.ping()
        return True
    except Exception:
        return False
```

## 📚 Best Practices

1. **Use Structured Logging**: Always log in JSON format for easy parsing
2. **Add Context**: Include trace_id, agent_id, request_id in logs
3. **Set Appropriate Log Levels**: DEBUG in dev, INFO/WARNING in prod
4. **Monitor Key Metrics**: Error rates, latency, throughput, resource usage
5. **Set Up Alerts**: For critical issues that need immediate attention
6. **Create Dashboards**: For at-a-glance system health
7. **Trace Critical Paths**: End-to-end request flows
8. **Regular Reviews**: Review logs and metrics weekly

## 📚 Related Documentation

- [Configuration](CONFIGURATION.md) - Observability configuration
- [Deployment](DEPLOYMENT.md) - Production monitoring setup
- [Security](SECURITY.md) - Security monitoring
- [Troubleshooting](TROUBLESHOOTING.md) - Debugging with logs

---

**Monitor everything. Trust nothing. Verify always.**
