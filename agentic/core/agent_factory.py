"""
Agent factory for dynamic agent creation.

Provides:
- Agent creation from templates
- Agent creation from specifications
- Agent cloning
- Template management
"""

import asyncio
from typing import Any, Callable, Dict, List, Optional, Type
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from agentic.core.base_agent import AgentConfig
from agentic.core.lifecycle_manager import (
    CascadePolicy,
    SpawnPermission,
    get_lifecycle_manager,
)
from agentic.core.types import AgentCapability, AgentStatus
from agentic.observability.logger import AgenticLogger


class AgentTemplate(BaseModel):
    """Template for creating agents."""

    template_id: str
    agent_type: str
    description: str
    capabilities: List[AgentCapability] = Field(default_factory=list)
    default_config: Dict[str, Any] = Field(default_factory=dict)
    spawn_permission: SpawnPermission = SpawnPermission.LIMITED
    cascade_policy: CascadePolicy = CascadePolicy.CASCADE_ALL
    default_ttl_seconds: Optional[int] = None
    tags: List[str] = Field(default_factory=list)


class AgentSpecification(BaseModel):
    """Specification for creating a new agent."""

    agent_type: str
    agent_id: Optional[UUID] = None
    name: Optional[str] = None
    capabilities: List[AgentCapability] = Field(default_factory=list)
    config: Dict[str, Any] = Field(default_factory=dict)
    parent_id: Optional[UUID] = None
    ttl_seconds: Optional[int] = None
    spawn_permission: SpawnPermission = SpawnPermission.LIMITED
    cascade_policy: CascadePolicy = CascadePolicy.CASCADE_ALL
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AgentFactoryError(Exception):
    """Base exception for agent factory errors."""

    pass


class TemplateNotFoundError(AgentFactoryError):
    """Raised when template is not found."""

    pass


class AgentFactory:
    """
    Factory for creating agents dynamically.

    Features:
    - Create agents from templates
    - Create agents from specifications
    - Clone existing agents
    - Template management
    - Integration with lifecycle manager
    """

    def __init__(self):
        self.logger = AgenticLogger(__name__)
        self.lifecycle_manager = get_lifecycle_manager()

        # Template storage
        self._templates: Dict[str, AgentTemplate] = {}

        # Agent class registry (agent_type -> class)
        self._agent_classes: Dict[str, Type] = {}

        # Custom factory functions (agent_type -> factory_func)
        self._factory_functions: Dict[str, Callable] = {}

        self._lock = asyncio.Lock()

    def register_template(self, template: AgentTemplate) -> None:
        """
        Register an agent template.

        Args:
            template: Agent template to register
        """
        self._templates[template.template_id] = template

        self.logger.info(
            "template_registered",
            template_id=template.template_id,
            agent_type=template.agent_type,
        )

    def unregister_template(self, template_id: str) -> bool:
        """
        Unregister a template.

        Args:
            template_id: Template ID

        Returns:
            True if unregistered, False if not found
        """
        if template_id in self._templates:
            del self._templates[template_id]
            self.logger.info("template_unregistered", template_id=template_id)
            return True
        return False

    def get_template(self, template_id: str) -> Optional[AgentTemplate]:
        """Get a template by ID."""
        return self._templates.get(template_id)

    def list_templates(
        self,
        agent_type: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> List[AgentTemplate]:
        """
        List templates with optional filtering.

        Args:
            agent_type: Filter by agent type
            tags: Filter by tags

        Returns:
            List of matching templates
        """
        templates = list(self._templates.values())

        if agent_type:
            templates = [t for t in templates if t.agent_type == agent_type]

        if tags:
            templates = [
                t for t in templates if any(tag in t.tags for tag in tags)
            ]

        return templates

    def register_agent_class(self, agent_type: str, agent_class: Type) -> None:
        """
        Register an agent class for a type.

        Args:
            agent_type: Agent type name
            agent_class: Agent class (should inherit from BaseAgent)
        """
        self._agent_classes[agent_type] = agent_class

        self.logger.info(
            "agent_class_registered",
            agent_type=agent_type,
            class_name=agent_class.__name__,
        )

    def register_factory_function(
        self,
        agent_type: str,
        factory_func: Callable,
    ) -> None:
        """
        Register a custom factory function for an agent type.

        Args:
            agent_type: Agent type name
            factory_func: Factory function that creates agent instance
        """
        self._factory_functions[agent_type] = factory_func

        self.logger.info(
            "factory_function_registered",
            agent_type=agent_type,
        )

    async def create_from_template(
        self,
        template_id: str,
        parent_id: Optional[UUID] = None,
        config_overrides: Optional[Dict[str, Any]] = None,
        name: Optional[str] = None,
    ) -> Any:
        """
        Create an agent from a template.

        Args:
            template_id: Template ID
            parent_id: Optional parent agent ID
            config_overrides: Configuration overrides
            name: Optional agent name

        Returns:
            Created agent instance

        Raises:
            TemplateNotFoundError: If template not found
            AgentFactoryError: If creation fails
        """
        template = self.get_template(template_id)
        if not template:
            raise TemplateNotFoundError(f"Template '{template_id}' not found")

        # Build specification from template
        config = template.default_config.copy()
        if config_overrides:
            config.update(config_overrides)

        spec = AgentSpecification(
            agent_type=template.agent_type,
            name=name,
            capabilities=template.capabilities.copy(),
            config=config,
            parent_id=parent_id,
            ttl_seconds=template.default_ttl_seconds,
            spawn_permission=template.spawn_permission,
            cascade_policy=template.cascade_policy,
            metadata={"template_id": template_id},
        )

        return await self.create_from_specification(spec)

    async def create_from_specification(
        self,
        spec: AgentSpecification,
    ) -> Any:
        """
        Create an agent from a specification.

        Args:
            spec: Agent specification

        Returns:
            Created agent instance

        Raises:
            AgentFactoryError: If creation fails
        """
        async with self._lock:
            # Generate agent ID if not provided
            agent_id = spec.agent_id or uuid4()

            # Check spawn permission if has parent
            if spec.parent_id:
                allowed, reason = await self.lifecycle_manager.check_spawn_permission(
                    spec.parent_id, count=1
                )

                if not allowed:
                    raise AgentFactoryError(f"Spawn permission denied: {reason}")

            # Create agent instance
            agent = await self._create_agent_instance(agent_id, spec)

            # Register with lifecycle manager
            await self.lifecycle_manager.register_agent(
                agent_id=agent_id,
                agent_type=spec.agent_type,
                parent_id=spec.parent_id,
                ttl_seconds=spec.ttl_seconds,
                spawn_permission=spec.spawn_permission,
                cascade_policy=spec.cascade_policy,
                metadata=spec.metadata,
            )

            self.logger.info(
                "agent_created_from_spec",
                agent_id=agent_id,
                agent_type=spec.agent_type,
                parent_id=spec.parent_id,
            )

            return agent

    async def _create_agent_instance(
        self,
        agent_id: UUID,
        spec: AgentSpecification,
    ) -> Any:
        """
        Create actual agent instance.

        Args:
            agent_id: Agent ID
            spec: Agent specification

        Returns:
            Agent instance
        """
        agent_type = spec.agent_type

        # Try custom factory function first
        if agent_type in self._factory_functions:
            factory_func = self._factory_functions[agent_type]
            return await factory_func(agent_id, spec)

        # Try registered agent class
        if agent_type in self._agent_classes:
            agent_class = self._agent_classes[agent_type]

            # Create AgentConfig from spec
            agent_config = AgentConfig(
                name=spec.name or f"{agent_type}_{agent_id.hex[:8]}",
                description=spec.metadata.get("description", f"{agent_type} agent"),
                agent_type=agent_type,
                capabilities=spec.capabilities,
                parent_id=spec.parent_id,
                config=spec.config,
            )

            # Create instance with config
            agent = agent_class(config=agent_config)

            # Initialize the agent (builds state graph and runs init hooks)
            if hasattr(agent, 'initialize'):
                await agent.initialize()

            return agent

        # No registered way to create this agent type
        raise AgentFactoryError(
            f"No factory registered for agent type '{agent_type}'"
        )

    async def create_swarm(
        self,
        template_id: str,
        count: int,
        parent_id: Optional[UUID] = None,
        config_overrides: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Any]:
        """
        Create multiple agents from a template (swarm).

        Args:
            template_id: Template ID
            count: Number of agents to create
            parent_id: Optional parent agent ID
            config_overrides: Optional list of config overrides per agent

        Returns:
            List of created agent instances

        Raises:
            TemplateNotFoundError: If template not found
            AgentFactoryError: If creation fails
        """
        template = self.get_template(template_id)
        if not template:
            raise TemplateNotFoundError(f"Template '{template_id}' not found")

        # Check spawn permission if has parent
        if parent_id:
            allowed, reason = await self.lifecycle_manager.check_spawn_permission(
                parent_id, count=count
            )

            if not allowed:
                raise AgentFactoryError(f"Spawn permission denied: {reason}")

        # Create agents
        agents = []

        for i in range(count):
            config = config_overrides[i] if config_overrides and i < len(config_overrides) else None

            try:
                agent = await self.create_from_template(
                    template_id=template_id,
                    parent_id=parent_id,
                    config_overrides=config,
                    name=f"{template.agent_type}_swarm_{i}",
                )
                agents.append(agent)

            except Exception as e:
                self.logger.error(
                    "swarm_creation_failed",
                    template_id=template_id,
                    index=i,
                    error=str(e),
                )
                # Continue creating other agents

        self.logger.info(
            "swarm_created",
            template_id=template_id,
            requested_count=count,
            created_count=len(agents),
            parent_id=parent_id,
        )

        return agents

    async def clone_agent(
        self,
        source_agent_id: UUID,
        parent_id: Optional[UUID] = None,
        preserve_state: bool = False,
    ) -> Any:
        """
        Clone an existing agent.

        Args:
            source_agent_id: ID of agent to clone
            parent_id: Optional parent for cloned agent
            preserve_state: Whether to preserve agent state

        Returns:
            Cloned agent instance

        Raises:
            AgentFactoryError: If cloning fails
        """
        # Get source agent info
        source_info = self.lifecycle_manager.get_agent_info(source_agent_id)
        if not source_info:
            raise AgentFactoryError(f"Source agent {source_agent_id} not found")

        # Build specification from source
        spec = AgentSpecification(
            agent_type=source_info.agent_type,
            parent_id=parent_id,
            ttl_seconds=source_info.ttl_seconds,
            spawn_permission=source_info.spawn_permission,
            metadata={
                **source_info.metadata,
                "cloned_from": str(source_agent_id),
            },
        )

        # Create clone
        clone = await self.create_from_specification(spec)

        self.logger.info(
            "agent_cloned",
            source_id=source_agent_id,
            clone_id=clone.agent_id if hasattr(clone, "agent_id") else "unknown",
        )

        return clone

    def get_statistics(self) -> Dict[str, Any]:
        """Get factory statistics."""
        return {
            "registered_templates": len(self._templates),
            "registered_agent_classes": len(self._agent_classes),
            "registered_factory_functions": len(self._factory_functions),
            "templates_by_type": {
                agent_type: len([t for t in self._templates.values() if t.agent_type == agent_type])
                for agent_type in set(t.agent_type for t in self._templates.values())
            },
        }


# Global agent factory instance
_global_agent_factory: Optional[AgentFactory] = None


def get_agent_factory() -> AgentFactory:
    """Get the global agent factory instance."""
    global _global_agent_factory
    if _global_agent_factory is None:
        _global_agent_factory = AgentFactory()
    return _global_agent_factory
