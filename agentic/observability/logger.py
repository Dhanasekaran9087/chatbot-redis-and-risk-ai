"""
Structured logging with correlation IDs.

Provides:
- Structured logging with structlog
- Correlation ID tracking
- Log level management
- Integration with observability stack
"""

import logging
import sys
from typing import Any, Dict, Optional
from uuid import UUID, uuid4

import structlog
from structlog.types import Processor

from config.settings import get_settings


class LogContext:
    """Thread-local log context for correlation IDs."""

    def __init__(self):
        self._context: Dict[str, Any] = {}

    def set(self, key: str, value: Any) -> None:
        """Set a context value."""
        self._context[key] = value

    def get(self, key: str) -> Optional[Any]:
        """Get a context value."""
        return self._context.get(key)

    def clear(self) -> None:
        """Clear the context."""
        self._context.clear()

    def get_all(self) -> Dict[str, Any]:
        """Get all context values."""
        return self._context.copy()


# Global log context
_log_context = LogContext()


def get_log_context() -> LogContext:
    """Get the global log context."""
    return _log_context


def configure_logging() -> None:
    """Configure structured logging."""
    settings = get_settings()

    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, settings.log_level.value),
    )

    # Shared processors
    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    # Development vs production processors
    if settings.environment.value == "development":
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(),
        ]
    else:
        processors = shared_processors + [
            structlog.processors.JSONRenderer(),
        ]

    # Configure structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    Get a structured logger.

    Example:
        logger = get_logger(__name__)
        logger.info("agent_started", agent_id=str(agent.id), agent_type="executor")
    """
    return structlog.get_logger(name)


class AgenticLogger:
    """
    Enhanced logger for the agentic framework.
    """

    def __init__(self, name: str):
        self.logger = get_logger(name)
        self._correlation_id: Optional[str] = None

    def set_correlation_id(self, correlation_id: str) -> None:
        """Set correlation ID for all subsequent logs."""
        self._correlation_id = correlation_id
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)

    def clear_correlation_id(self) -> None:
        """Clear correlation ID."""
        self._correlation_id = None
        structlog.contextvars.clear_contextvars()

    def bind(self, **kwargs: Any) -> None:
        """Bind context variables."""
        structlog.contextvars.bind_contextvars(**kwargs)

    def unbind(self, *keys: str) -> None:
        """Unbind context variables."""
        structlog.contextvars.unbind_contextvars(*keys)

    def _add_context(self, **kwargs: Any) -> Dict[str, Any]:
        """Add context to log kwargs."""
        context = {}

        # Add correlation ID if set
        if self._correlation_id:
            context["correlation_id"] = self._correlation_id

        # Add any global context
        context.update(get_log_context().get_all())

        # Add kwargs
        context.update(kwargs)

        return context

    def debug(self, event: str, **kwargs: Any) -> None:
        """Log debug message."""
        self.logger.debug(event, **self._add_context(**kwargs))

    def info(self, event: str, **kwargs: Any) -> None:
        """Log info message."""
        self.logger.info(event, **self._add_context(**kwargs))

    def warning(self, event: str, **kwargs: Any) -> None:
        """Log warning message."""
        self.logger.warning(event, **self._add_context(**kwargs))

    def error(self, event: str, **kwargs: Any) -> None:
        """Log error message."""
        self.logger.error(event, **self._add_context(**kwargs))

    def critical(self, event: str, **kwargs: Any) -> None:
        """Log critical message."""
        self.logger.critical(event, **self._add_context(**kwargs))

    def log_agent_event(
        self,
        event: str,
        agent_id: UUID,
        agent_type: str,
        **kwargs: Any,
    ) -> None:
        """Log an agent event."""
        self.info(
            event,
            agent_id=str(agent_id),
            agent_type=agent_type,
            **kwargs,
        )

    def log_message_event(
        self,
        event: str,
        message_id: UUID,
        sender_id: UUID,
        recipient_id: UUID,
        message_type: str,
        **kwargs: Any,
    ) -> None:
        """Log a message event."""
        self.info(
            event,
            message_id=str(message_id),
            sender_id=str(sender_id),
            recipient_id=str(recipient_id),
            message_type=message_type,
            **kwargs,
        )

    def log_task_event(
        self,
        event: str,
        task_id: str,
        agent_id: UUID,
        **kwargs: Any,
    ) -> None:
        """Log a task event."""
        self.info(
            event,
            task_id=task_id,
            agent_id=str(agent_id),
            **kwargs,
        )

    def log_error_with_trace(
        self,
        event: str,
        error: Exception,
        **kwargs: Any,
    ) -> None:
        """Log an error with stack trace."""
        self.error(
            event,
            error_type=type(error).__name__,
            error_message=str(error),
            exc_info=True,
            **kwargs,
        )


# Initialize logging on module import
configure_logging()
