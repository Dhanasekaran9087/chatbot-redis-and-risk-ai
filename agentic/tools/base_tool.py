"""
Base tool classes and interfaces.

Provides:
- Abstract tool interface
- Tool metadata and parameter definitions
- Execution result types
- Tool categories and permissions
"""

from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Type, Union
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, validator


class ToolCategory(str, Enum):
    """Tool categories for organization."""

    SEARCH = "search"
    FILE_OPERATIONS = "file_operations"
    DATA_PROCESSING = "data_processing"
    COMMUNICATION = "communication"
    CALCULATION = "calculation"
    WEB_SCRAPING = "web_scraping"
    DATABASE = "database"
    API = "api"
    CODE_EXECUTION = "code_execution"
    SYSTEM = "system"
    CUSTOM = "custom"


class ToolPermission(str, Enum):
    """Tool execution permissions."""

    READ = "read"
    WRITE = "write"
    EXECUTE = "execute"
    NETWORK = "network"
    FILE_SYSTEM = "file_system"
    DATABASE = "database"
    ADMIN = "admin"


class ParameterType(str, Enum):
    """Parameter types for tool inputs."""

    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"
    ANY = "any"


class ToolParameterDefinition(BaseModel):
    """Definition of a tool parameter."""

    name: str
    type: ParameterType
    description: str
    required: bool = True
    default: Optional[Any] = None
    enum: Optional[List[Any]] = None
    min_value: Optional[Union[int, float]] = None
    max_value: Optional[Union[int, float]] = None
    pattern: Optional[str] = None  # Regex pattern for strings
    min_length: Optional[int] = None
    max_length: Optional[int] = None

    @validator("default")
    def validate_default(cls, v, values):
        """Validate default value matches type."""
        if v is None:
            return v

        param_type = values.get("type")
        if param_type == ParameterType.STRING and not isinstance(v, str):
            raise ValueError("Default must be string")
        elif param_type == ParameterType.INTEGER and not isinstance(v, int):
            raise ValueError("Default must be integer")
        elif param_type == ParameterType.FLOAT and not isinstance(v, (int, float)):
            raise ValueError("Default must be float")
        elif param_type == ParameterType.BOOLEAN and not isinstance(v, bool):
            raise ValueError("Default must be boolean")
        elif param_type == ParameterType.ARRAY and not isinstance(v, list):
            raise ValueError("Default must be array")
        elif param_type == ParameterType.OBJECT and not isinstance(v, dict):
            raise ValueError("Default must be object")

        return v


class ToolMetadata(BaseModel):
    """Metadata for a tool."""

    name: str = Field(..., description="Unique tool name")
    display_name: str = Field(..., description="Human-readable name")
    description: str = Field(..., description="Tool description")
    category: ToolCategory = ToolCategory.CUSTOM
    version: str = "1.0.0"
    author: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    required_permissions: List[ToolPermission] = Field(default_factory=list)
    is_dangerous: bool = Field(
        default=False, description="Whether tool has destructive capabilities"
    )
    requires_confirmation: bool = Field(
        default=False, description="Whether to require user confirmation"
    )
    timeout_seconds: int = Field(default=300, description="Execution timeout")
    rate_limit_per_minute: Optional[int] = None


class ToolExecutionStatus(str, Enum):
    """Tool execution status."""

    SUCCESS = "success"
    FAILURE = "failure"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    RATE_LIMITED = "rate_limited"
    PERMISSION_DENIED = "permission_denied"


class ToolExecutionResult(BaseModel):
    """Result of tool execution."""

    tool_name: str
    execution_id: UUID = Field(default_factory=uuid4)
    status: ToolExecutionStatus
    output: Optional[Any] = None
    error: Optional[str] = None
    started_at: datetime
    completed_at: datetime
    duration_ms: float
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @property
    def success(self) -> bool:
        """Check if execution was successful."""
        return self.status == ToolExecutionStatus.SUCCESS


class ToolExecutionContext(BaseModel):
    """Context for tool execution."""

    agent_id: UUID
    session_id: Optional[UUID] = None
    user_id: Optional[str] = None
    permissions: List[ToolPermission] = Field(default_factory=list)
    environment: Dict[str, Any] = Field(default_factory=dict)
    trace_id: Optional[str] = None


class BaseTool(ABC):
    """
    Abstract base class for all tools.

    Tools are reusable capabilities that agents can use to interact
    with external systems, process data, or perform actions.
    """

    def __init__(self, metadata: ToolMetadata):
        self.metadata = metadata
        self._parameters: List[ToolParameterDefinition] = []
        self._setup_parameters()

    @abstractmethod
    def _setup_parameters(self) -> None:
        """Setup tool parameters. Must be implemented by subclasses."""
        pass

    @abstractmethod
    async def _execute(
        self, parameters: Dict[str, Any], context: ToolExecutionContext
    ) -> Any:
        """
        Execute the tool with given parameters.

        Args:
            parameters: Validated parameters
            context: Execution context

        Returns:
            Tool output
        """
        pass

    def add_parameter(self, parameter: ToolParameterDefinition) -> None:
        """Add a parameter definition."""
        self._parameters.append(parameter)

    def get_parameters(self) -> List[ToolParameterDefinition]:
        """Get parameter definitions."""
        return self._parameters.copy()

    def validate_parameters(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and normalize parameters.

        Args:
            parameters: Raw parameters

        Returns:
            Validated parameters

        Raises:
            ValueError: If validation fails
        """
        validated = {}

        # Check required parameters
        for param_def in self._parameters:
            value = parameters.get(param_def.name)

            # Handle missing parameters
            if value is None:
                if param_def.required and param_def.default is None:
                    raise ValueError(f"Required parameter '{param_def.name}' missing")
                value = param_def.default

            # Skip None values
            if value is None:
                continue

            # Type validation
            if param_def.type == ParameterType.STRING:
                if not isinstance(value, str):
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be string, got {type(value)}"
                    )
                if param_def.min_length and len(value) < param_def.min_length:
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be at least {param_def.min_length} characters"
                    )
                if param_def.max_length and len(value) > param_def.max_length:
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be at most {param_def.max_length} characters"
                    )

            elif param_def.type == ParameterType.INTEGER:
                if not isinstance(value, int):
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be integer, got {type(value)}"
                    )
                if param_def.min_value and value < param_def.min_value:
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be >= {param_def.min_value}"
                    )
                if param_def.max_value and value > param_def.max_value:
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be <= {param_def.max_value}"
                    )

            elif param_def.type == ParameterType.FLOAT:
                if not isinstance(value, (int, float)):
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be float, got {type(value)}"
                    )
                value = float(value)
                if param_def.min_value and value < param_def.min_value:
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be >= {param_def.min_value}"
                    )
                if param_def.max_value and value > param_def.max_value:
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be <= {param_def.max_value}"
                    )

            elif param_def.type == ParameterType.BOOLEAN:
                if not isinstance(value, bool):
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be boolean, got {type(value)}"
                    )

            elif param_def.type == ParameterType.ARRAY:
                if not isinstance(value, list):
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be array, got {type(value)}"
                    )

            elif param_def.type == ParameterType.OBJECT:
                if not isinstance(value, dict):
                    raise ValueError(
                        f"Parameter '{param_def.name}' must be object, got {type(value)}"
                    )

            # Enum validation
            if param_def.enum and value not in param_def.enum:
                raise ValueError(
                    f"Parameter '{param_def.name}' must be one of {param_def.enum}"
                )

            validated[param_def.name] = value

        return validated

    async def execute(
        self,
        parameters: Dict[str, Any],
        context: ToolExecutionContext,
    ) -> ToolExecutionResult:
        """
        Execute tool with validation and error handling.

        Args:
            parameters: Tool parameters
            context: Execution context

        Returns:
            Execution result
        """
        started_at = datetime.utcnow()

        try:
            # Validate permissions
            for required_perm in self.metadata.required_permissions:
                if required_perm not in context.permissions:
                    return ToolExecutionResult(
                        tool_name=self.metadata.name,
                        status=ToolExecutionStatus.PERMISSION_DENIED,
                        error=f"Missing required permission: {required_perm}",
                        started_at=started_at,
                        completed_at=datetime.utcnow(),
                        duration_ms=0,
                    )

            # Validate parameters
            validated_params = self.validate_parameters(parameters)

            # Execute
            output = await self._execute(validated_params, context)

            completed_at = datetime.utcnow()
            duration_ms = (completed_at - started_at).total_seconds() * 1000

            return ToolExecutionResult(
                tool_name=self.metadata.name,
                status=ToolExecutionStatus.SUCCESS,
                output=output,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
            )

        except ValueError as e:
            # Parameter validation error
            completed_at = datetime.utcnow()
            duration_ms = (completed_at - started_at).total_seconds() * 1000

            return ToolExecutionResult(
                tool_name=self.metadata.name,
                status=ToolExecutionStatus.FAILURE,
                error=f"Parameter validation failed: {str(e)}",
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
            )

        except Exception as e:
            # Execution error
            completed_at = datetime.utcnow()
            duration_ms = (completed_at - started_at).total_seconds() * 1000

            return ToolExecutionResult(
                tool_name=self.metadata.name,
                status=ToolExecutionStatus.FAILURE,
                error=f"Execution failed: {str(e)}",
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
            )

    def to_openai_function(self) -> Dict[str, Any]:
        """
        Convert tool to OpenAI function calling format.

        Returns:
            Function definition
        """
        properties = {}
        required = []

        for param in self._parameters:
            prop = {
                "type": param.type.value,
                "description": param.description,
            }

            if param.enum:
                prop["enum"] = param.enum

            properties[param.name] = prop

            if param.required:
                required.append(param.name)

        return {
            "name": self.metadata.name,
            "description": self.metadata.description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        }

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(name={self.metadata.name})>"
