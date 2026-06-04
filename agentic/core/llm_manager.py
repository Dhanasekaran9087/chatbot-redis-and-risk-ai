"""
LLM Manager with multi-provider support and intelligent fallback.

Provides:
- Multi-provider support (OpenAI, Anthropic, etc.)
- Intelligent routing based on cost, latency, and capability
- Fallback chain configuration
- Request caching
- Token budget management
"""

import asyncio
import hashlib
import time
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from config.settings import get_settings
from agentic.observability.logger import AgenticLogger
from agentic.observability.metrics import get_metrics


class LLMProvider(str, Enum):
    """Supported LLM providers."""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    AZURE = "azure"
    LOCAL = "local"


class LLMCapability(str, Enum):
    """LLM capabilities."""

    TEXT_GENERATION = "text_generation"
    CHAT = "chat"
    CODE_GENERATION = "code_generation"
    FUNCTION_CALLING = "function_calling"
    VISION = "vision"
    EMBEDDINGS = "embeddings"


class LLMModel(BaseModel):
    """LLM model configuration."""

    provider: LLMProvider
    model_name: str
    capabilities: List[LLMCapability]
    max_tokens: int
    cost_per_1k_input_tokens: float
    cost_per_1k_output_tokens: float
    avg_latency_ms: float = Field(default=1000.0)
    max_requests_per_minute: int = Field(default=60)


# Model configurations
AVAILABLE_MODELS = {
    "gpt-4-turbo-preview": LLMModel(
        provider=LLMProvider.OPENAI,
        model_name="gpt-4-turbo-preview",
        capabilities=[
            LLMCapability.TEXT_GENERATION,
            LLMCapability.CHAT,
            LLMCapability.CODE_GENERATION,
            LLMCapability.FUNCTION_CALLING,
            LLMCapability.VISION,
        ],
        max_tokens=128000,
        cost_per_1k_input_tokens=0.01,
        cost_per_1k_output_tokens=0.03,
        avg_latency_ms=2000.0,
    ),
    "gpt-3.5-turbo": LLMModel(
        provider=LLMProvider.OPENAI,
        model_name="gpt-3.5-turbo",
        capabilities=[
            LLMCapability.TEXT_GENERATION,
            LLMCapability.CHAT,
            LLMCapability.CODE_GENERATION,
            LLMCapability.FUNCTION_CALLING,
        ],
        max_tokens=16385,
        cost_per_1k_input_tokens=0.0005,
        cost_per_1k_output_tokens=0.0015,
        avg_latency_ms=800.0,
    ),
    "claude-3-opus": LLMModel(
        provider=LLMProvider.ANTHROPIC,
        model_name="claude-3-opus-20240229",
        capabilities=[
            LLMCapability.TEXT_GENERATION,
            LLMCapability.CHAT,
            LLMCapability.CODE_GENERATION,
            LLMCapability.VISION,
        ],
        max_tokens=200000,
        cost_per_1k_input_tokens=0.015,
        cost_per_1k_output_tokens=0.075,
        avg_latency_ms=3000.0,
    ),
}


class LLMRequest(BaseModel):
    """LLM request."""

    messages: List[Dict[str, str]]
    model: Optional[str] = None
    temperature: float = Field(default=0.7)
    max_tokens: Optional[int] = None
    required_capabilities: List[LLMCapability] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    """LLM response."""

    content: str
    model_used: str
    provider: LLMProvider
    prompt_tokens: int
    completion_tokens: int
    total_cost: float
    latency_ms: float
    cached: bool = Field(default=False)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RouteStrategy(str, Enum):
    """Routing strategies."""

    COST_OPTIMIZED = "cost_optimized"
    LATENCY_OPTIMIZED = "latency_optimized"
    QUALITY_OPTIMIZED = "quality_optimized"
    BALANCED = "balanced"


class LLMCache:
    """Simple in-memory cache for LLM responses."""

    def __init__(self, ttl_seconds: int = 3600):
        self._cache: Dict[str, Tuple[LLMResponse, datetime]] = {}
        self._ttl = timedelta(seconds=ttl_seconds)

    def _compute_key(self, request: LLMRequest) -> str:
        """Compute cache key for a request."""
        # Create a deterministic key from request
        key_data = {
            "messages": request.messages,
            "model": request.model,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        key_str = str(sorted(key_data.items()))
        return hashlib.sha256(key_str.encode()).hexdigest()

    def get(self, request: LLMRequest) -> Optional[LLMResponse]:
        """Get cached response."""
        key = self._compute_key(request)
        if key in self._cache:
            response, timestamp = self._cache[key]
            if datetime.utcnow() - timestamp < self._ttl:
                response.cached = True
                return response
            else:
                # Expired
                del self._cache[key]
        return None

    def set(self, request: LLMRequest, response: LLMResponse) -> None:
        """Cache a response."""
        key = self._compute_key(request)
        self._cache[key] = (response, datetime.utcnow())

    def clear(self) -> None:
        """Clear the cache."""
        self._cache.clear()


class LLMManager:
    """
    Manages LLM interactions with intelligent routing and fallback.
    """

    def __init__(
        self,
        default_model: Optional[str] = None,
        fallback_chain: Optional[List[str]] = None,
        route_strategy: RouteStrategy = RouteStrategy.BALANCED,
        enable_cache: bool = True,
    ):
        self.settings = get_settings()
        self.logger = AgenticLogger(__name__)
        self.metrics = get_metrics()

        self.default_model = default_model or self.settings.default_model
        self.fallback_chain = fallback_chain or self.settings.fallback_models
        self.route_strategy = route_strategy

        # Cache
        self.cache = LLMCache() if enable_cache else None

        # Rate limiting
        self._request_counts: Dict[str, List[datetime]] = {}

        # Model stats for adaptive routing
        self._model_stats: Dict[str, Dict[str, Any]] = {}

    def _select_model(
        self,
        request: LLMRequest,
    ) -> str:
        """
        Select the best model for a request based on routing strategy.
        """
        # If model specified, use it
        if request.model:
            return request.model

        # Filter models by required capabilities
        candidate_models = []
        for model_name, model_config in AVAILABLE_MODELS.items():
            # Check capabilities
            has_required = all(
                cap in model_config.capabilities for cap in request.required_capabilities
            )
            if not has_required:
                continue

            # Check token limit
            if request.max_tokens and request.max_tokens > model_config.max_tokens:
                continue

            candidate_models.append((model_name, model_config))

        if not candidate_models:
            # Fall back to default
            return self.default_model

        # Score models based on strategy
        def score_model(model_tuple: Tuple[str, LLMModel]) -> float:
            _, model = model_tuple
            score = 0.0

            if self.route_strategy == RouteStrategy.COST_OPTIMIZED:
                # Lower cost is better (invert for scoring)
                avg_cost = (
                    model.cost_per_1k_input_tokens + model.cost_per_1k_output_tokens
                ) / 2
                score = 1.0 / (avg_cost + 0.001)

            elif self.route_strategy == RouteStrategy.LATENCY_OPTIMIZED:
                # Lower latency is better (invert for scoring)
                score = 1.0 / (model.avg_latency_ms + 1)

            elif self.route_strategy == RouteStrategy.QUALITY_OPTIMIZED:
                # Prefer more capable models
                score = len(model.capabilities) * 100

            else:  # BALANCED
                # Balance cost, latency, and capabilities
                cost_score = 1.0 / (
                    (model.cost_per_1k_input_tokens + model.cost_per_1k_output_tokens) / 2
                    + 0.001
                )
                latency_score = 1.0 / (model.avg_latency_ms + 1)
                capability_score = len(model.capabilities)
                score = cost_score * 0.3 + latency_score * 0.4 + capability_score * 0.3

            return score

        # Select best model
        best_model = max(candidate_models, key=score_model)
        return best_model[0]

    def _check_rate_limit(self, model_name: str) -> bool:
        """Check if rate limit allows request."""
        model = AVAILABLE_MODELS.get(model_name)
        if not model:
            return True

        # Clean old requests
        now = datetime.utcnow()
        cutoff = now - timedelta(minutes=1)

        if model_name in self._request_counts:
            self._request_counts[model_name] = [
                ts for ts in self._request_counts[model_name] if ts > cutoff
            ]
        else:
            self._request_counts[model_name] = []

        # Check limit
        if len(self._request_counts[model_name]) >= model.max_requests_per_minute:
            return False

        return True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Generate a response with automatic fallback.
        """
        # Check cache
        if self.cache:
            cached_response = self.cache.get(request)
            if cached_response:
                self.logger.info("llm_cache_hit", model=cached_response.model_used)
                return cached_response

        # Select model
        selected_model = self._select_model(request)

        # Try primary model and fallbacks
        models_to_try = [selected_model] + [
            m for m in self.fallback_chain if m != selected_model
        ]

        last_error = None

        for model_name in models_to_try:
            try:
                # Check rate limit
                if not self._check_rate_limit(model_name):
                    self.logger.warning("llm_rate_limited", model=model_name)
                    continue

                # Execute request
                response = await self._execute_request(model_name, request)

                # Record success in metrics
                self.metrics.record_llm_request(
                    provider=response.provider.value,
                    model=model_name,
                    success=True,
                    latency_seconds=response.latency_ms / 1000,
                    prompt_tokens=response.prompt_tokens,
                    completion_tokens=response.completion_tokens,
                )

                # Cache response
                if self.cache:
                    self.cache.set(request, response)

                return response

            except Exception as e:
                last_error = e
                self.logger.error(
                    "llm_request_failed",
                    model=model_name,
                    error=str(e),
                )
                # Try next model in fallback chain
                continue

        # All models failed
        raise Exception(f"All LLM providers failed. Last error: {last_error}")

    async def _execute_request(
        self,
        model_name: str,
        request: LLMRequest,
    ) -> LLMResponse:
        """
        Execute a request against a specific model.

        In a real implementation, this would call the actual LLM API.
        This is a mock implementation.
        """
        model_config = AVAILABLE_MODELS.get(model_name)
        if not model_config:
            raise ValueError(f"Unknown model: {model_name}")

        # Record request
        if model_name not in self._request_counts:
            self._request_counts[model_name] = []
        self._request_counts[model_name].append(datetime.utcnow())

        # Simulate API call
        start_time = time.time()

        # Mock implementation - in production, call actual API
        await asyncio.sleep(model_config.avg_latency_ms / 1000)

        # Mock response
        content = "This is a mock response from the LLM."
        prompt_tokens = sum(len(msg["content"]) // 4 for msg in request.messages)
        completion_tokens = len(content) // 4

        latency_ms = (time.time() - start_time) * 1000

        # Calculate cost
        input_cost = (prompt_tokens / 1000) * model_config.cost_per_1k_input_tokens
        output_cost = (completion_tokens / 1000) * model_config.cost_per_1k_output_tokens
        total_cost = input_cost + output_cost

        response = LLMResponse(
            content=content,
            model_used=model_name,
            provider=model_config.provider,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_cost=total_cost,
            latency_ms=latency_ms,
        )

        return response


# Global LLM manager instance
_global_llm_manager: Optional[LLMManager] = None


def get_llm_manager() -> LLMManager:
    """Get the global LLM manager instance."""
    global _global_llm_manager
    if _global_llm_manager is None:
        _global_llm_manager = LLMManager()
    return _global_llm_manager
