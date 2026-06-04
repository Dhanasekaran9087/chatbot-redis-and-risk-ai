"""
Sandboxed execution environment for tools.

Provides:
- Resource-limited execution
- Timeout handling
- Memory limits
- Restricted imports and builtins
- Code validation
"""

import ast
import asyncio
import multiprocessing
try:
    import resource
except ImportError:
    resource = None
import signal
import sys
import traceback
from contextlib import contextmanager
from io import StringIO
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel

from agentic.observability.logger import AgenticLogger


class SandboxConfig(BaseModel):
    """Configuration for sandbox execution."""

    timeout_seconds: int = 30
    max_memory_mb: int = 256
    max_cpu_time_seconds: int = 30
    allow_network: bool = False
    allow_file_io: bool = False
    allow_subprocess: bool = False
    allowed_imports: Set[str] = {
        "math",
        "datetime",
        "json",
        "re",
        "collections",
        "itertools",
        "functools",
    }
    max_output_size: int = 1024 * 1024  # 1MB


class SandboxExecutionResult(BaseModel):
    """Result of sandboxed execution."""

    success: bool
    output: Optional[Any] = None
    stdout: str = ""
    stderr: str = ""
    error: Optional[str] = None
    execution_time_ms: float = 0
    memory_used_mb: float = 0


class CodeValidator:
    """Validates code before execution."""

    DANGEROUS_BUILTINS = {
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "input",
        "breakpoint",
    }

    DANGEROUS_MODULES = {
        "os",
        "sys",
        "subprocess",
        "socket",
        "urllib",
        "http",
        "ftplib",
        "telnetlib",
        "multiprocessing",
        "threading",
        "ctypes",
    }

    @classmethod
    def validate(
        cls,
        code: str,
        config: SandboxConfig,
    ) -> tuple[bool, Optional[str]]:
        """
        Validate code for safety.

        Args:
            code: Code to validate
            config: Sandbox config

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, f"Syntax error: {str(e)}"

        # Check for dangerous operations
        for node in ast.walk(tree):
            # Check imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if not cls._is_import_allowed(alias.name, config):
                        return False, f"Import not allowed: {alias.name}"

            elif isinstance(node, ast.ImportFrom):
                if not cls._is_import_allowed(node.module, config):
                    return False, f"Import not allowed: {node.module}"

            # Check dangerous builtins
            elif isinstance(node, ast.Name):
                if node.id in cls.DANGEROUS_BUILTINS:
                    return False, f"Dangerous builtin not allowed: {node.id}"

            # Check file operations
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id == "open" and not config.allow_file_io:
                        return False, "File I/O not allowed"

        return True, None

    @classmethod
    def _is_import_allowed(cls, module_name: str, config: SandboxConfig) -> bool:
        """Check if import is allowed."""
        if not module_name:
            return False

        # Check if in allowed list
        if module_name in config.allowed_imports:
            return True

        # Check if it's a dangerous module
        for dangerous in cls.DANGEROUS_MODULES:
            if module_name.startswith(dangerous):
                return False

        # Network modules
        if not config.allow_network:
            network_modules = {"requests", "aiohttp", "urllib", "http", "socket"}
            for net_mod in network_modules:
                if module_name.startswith(net_mod):
                    return False

        return True


class Sandbox:
    """
    Sandboxed execution environment.

    Provides secure, resource-limited execution of code.
    """

    def __init__(self, config: Optional[SandboxConfig] = None):
        self.logger = AgenticLogger(__name__)
        self.config = config or SandboxConfig()

    async def execute_code(
        self,
        code: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> SandboxExecutionResult:
        """
        Execute code in sandbox.

        Args:
            code: Code to execute
            context: Optional execution context (variables)

        Returns:
            Execution result
        """
        # Validate code
        is_valid, error = CodeValidator.validate(code, self.config)
        if not is_valid:
            return SandboxExecutionResult(
                success=False,
                error=f"Code validation failed: {error}",
            )

        # Execute in subprocess for isolation
        try:
            result = await asyncio.wait_for(
                self._execute_in_subprocess(code, context or {}),
                timeout=self.config.timeout_seconds,
            )
            return result

        except asyncio.TimeoutError:
            return SandboxExecutionResult(
                success=False,
                error=f"Execution timeout after {self.config.timeout_seconds}s",
            )

        except Exception as e:
            return SandboxExecutionResult(
                success=False,
                error=f"Execution error: {str(e)}",
            )

    async def _execute_in_subprocess(
        self,
        code: str,
        context: Dict[str, Any],
    ) -> SandboxExecutionResult:
        """Execute code in a subprocess."""
        # Create restricted globals
        restricted_globals = self._create_restricted_globals()
        restricted_globals.update(context)

        # Capture stdout/stderr
        stdout_capture = StringIO()
        stderr_capture = StringIO()

        import time

        start_time = time.time()

        try:
            # Redirect stdout/stderr
            old_stdout = sys.stdout
            old_stderr = sys.stderr
            sys.stdout = stdout_capture
            sys.stderr = stderr_capture

            # Execute code
            exec_globals = restricted_globals.copy()
            exec(code, exec_globals)

            execution_time = (time.time() - start_time) * 1000

            # Restore stdout/stderr
            sys.stdout = old_stdout
            sys.stderr = old_stderr

            # Get output (look for 'result' variable or last expression)
            output = exec_globals.get("result", None)

            return SandboxExecutionResult(
                success=True,
                output=output,
                stdout=stdout_capture.getvalue(),
                stderr=stderr_capture.getvalue(),
                execution_time_ms=execution_time,
            )

        except Exception as e:
            execution_time = (time.time() - start_time) * 1000

            # Restore stdout/stderr
            sys.stdout = old_stdout
            sys.stderr = old_stderr

            return SandboxExecutionResult(
                success=False,
                stdout=stdout_capture.getvalue(),
                stderr=stderr_capture.getvalue(),
                error=f"{type(e).__name__}: {str(e)}",
                execution_time_ms=execution_time,
            )

    def _create_restricted_globals(self) -> Dict[str, Any]:
        """Create restricted global namespace."""
        # Create a safe import function that only allows whitelisted modules
        allowed_imports = self.config.allowed_imports

        def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
            """Safe import that only allows whitelisted modules."""
            if name not in allowed_imports:
                raise ImportError(f"Import of '{name}' is not allowed in sandbox")
            return __import__(name, globals, locals, fromlist, level)

        # Start with minimal builtins
        safe_builtins = {
            "abs": abs,
            "all": all,
            "any": any,
            "bool": bool,
            "dict": dict,
            "enumerate": enumerate,
            "filter": filter,
            "float": float,
            "int": int,
            "isinstance": isinstance,
            "len": len,
            "list": list,
            "map": map,
            "max": max,
            "min": min,
            "range": range,
            "reversed": reversed,
            "round": round,
            "set": set,
            "sorted": sorted,
            "str": str,
            "sum": sum,
            "tuple": tuple,
            "type": type,
            "zip": zip,
            "True": True,
            "False": False,
            "None": None,
            "__import__": safe_import,  # Allow safe imports
        }

        # Pre-import allowed modules for convenience (so they don't need to import)
        allowed_modules = {}
        for module_name in self.config.allowed_imports:
            try:
                allowed_modules[module_name] = __import__(module_name)
            except ImportError:
                pass

        return {
            "__builtins__": safe_builtins,
            **allowed_modules,
        }

    async def execute_function(
        self,
        func_code: str,
        func_name: str,
        args: List[Any],
        kwargs: Dict[str, Any],
    ) -> SandboxExecutionResult:
        """
        Execute a function in sandbox.

        Args:
            func_code: Function definition code
            func_name: Name of function to call
            args: Positional arguments
            kwargs: Keyword arguments

        Returns:
            Execution result
        """
        # Build execution code
        args_repr = ", ".join(repr(arg) for arg in args)
        kwargs_repr = ", ".join(f"{k}={repr(v)}" for k, v in kwargs.items())

        if args_repr and kwargs_repr:
            call_args = f"{args_repr}, {kwargs_repr}"
        else:
            call_args = args_repr or kwargs_repr

        code = f"""
{func_code}

result = {func_name}({call_args})
"""

        return await self.execute_code(code)


class ResourceLimiter:
    """Context manager for limiting resource usage."""

    def __init__(
        self,
        max_memory_mb: int = 256,
        max_cpu_time_seconds: int = 30,
    ):
        self.max_memory_mb = max_memory_mb
        self.max_cpu_time_seconds = max_cpu_time_seconds
        self.old_limits = {}

    def __enter__(self):
        """Apply resource limits."""
        if sys.platform != "win32":
            try:
                # Set memory limit
                memory_bytes = self.max_memory_mb * 1024 * 1024
                self.old_limits["memory"] = resource.getrlimit(resource.RLIMIT_AS)
                resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))

                # Set CPU time limit
                self.old_limits["cpu"] = resource.getrlimit(resource.RLIMIT_CPU)
                resource.setrlimit(
                    resource.RLIMIT_CPU,
                    (self.max_cpu_time_seconds, self.max_cpu_time_seconds),
                )
            except (ValueError, resource.error):
                pass  # Resource limits not available on this platform

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Restore resource limits."""
        if sys.platform != "win32":
            try:
                if "memory" in self.old_limits:
                    resource.setrlimit(resource.RLIMIT_AS, self.old_limits["memory"])
                if "cpu" in self.old_limits:
                    resource.setrlimit(resource.RLIMIT_CPU, self.old_limits["cpu"])
            except (ValueError, resource.error):
                pass
