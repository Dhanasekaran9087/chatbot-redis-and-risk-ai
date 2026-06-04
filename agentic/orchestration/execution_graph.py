"""
Execution graph builder and manager using LangGraph.

Provides:
- Visual workflow representation
- Graph construction utilities
- Node and edge management
- Graph validation
"""

from typing import Any, Callable, Dict, List, Optional, Set
from uuid import UUID, uuid4

from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from agentic.orchestration.state_manager import WorkflowState


class NodeType(str):
    """Types of nodes in execution graph."""

    START = "start"
    END = "end"
    TASK = "task"
    DECISION = "decision"
    PARALLEL = "parallel"
    MERGE = "merge"
    HUMAN = "human"
    AGENT = "agent"


class GraphNode(BaseModel):
    """A node in the execution graph."""

    node_id: str
    node_type: str
    name: str
    description: Optional[str] = None

    # Execution
    handler: Optional[Any] = None  # Callable
    agent_id: Optional[UUID] = None

    # Metadata
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        arbitrary_types_allowed = True


class GraphEdge(BaseModel):
    """An edge in the execution graph."""

    edge_id: UUID = Field(default_factory=uuid4)
    from_node: str
    to_node: str

    # Conditional edge
    condition: Optional[Any] = None  # Callable
    condition_value: Optional[str] = None  # Expected value for routing

    # Metadata
    label: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        arbitrary_types_allowed = True


class ExecutionGraph(BaseModel):
    """Execution graph representation."""

    graph_id: UUID = Field(default_factory=uuid4)
    name: str
    description: Optional[str] = None

    # Graph structure
    nodes: Dict[str, GraphNode] = Field(default_factory=dict)
    edges: List[GraphEdge] = Field(default_factory=list)

    # Entry and exit points
    entry_point: Optional[str] = None
    exit_points: Set[str] = Field(default_factory=set)

    # Compiled graph
    compiled_graph: Optional[Any] = None

    # Metadata
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        arbitrary_types_allowed = True

    def add_node(
        self,
        node_id: str,
        node_type: str,
        name: str,
        handler: Optional[Callable] = None,
        agent_id: Optional[UUID] = None,
        description: Optional[str] = None,
    ) -> GraphNode:
        """Add a node to the graph."""
        node = GraphNode(
            node_id=node_id,
            node_type=node_type,
            name=name,
            handler=handler,
            agent_id=agent_id,
            description=description,
        )

        self.nodes[node_id] = node
        return node

    def add_edge(
        self,
        from_node: str,
        to_node: str,
        condition: Optional[Callable] = None,
        condition_value: Optional[str] = None,
        label: Optional[str] = None,
    ) -> GraphEdge:
        """Add an edge to the graph."""
        edge = GraphEdge(
            from_node=from_node,
            to_node=to_node,
            condition=condition,
            condition_value=condition_value,
            label=label,
        )

        self.edges.append(edge)
        return edge

    def set_entry_point(self, node_id: str) -> None:
        """Set the entry point of the graph."""
        if node_id not in self.nodes:
            raise ValueError(f"Node {node_id} not found")
        self.entry_point = node_id

    def add_exit_point(self, node_id: str) -> None:
        """Add an exit point to the graph."""
        if node_id not in self.nodes:
            raise ValueError(f"Node {node_id} not found")
        self.exit_points.add(node_id)

    def validate(self) -> tuple[bool, Optional[str]]:
        """Validate the graph structure."""
        # Check entry point
        if not self.entry_point:
            return False, "No entry point defined"

        # Check exit points
        if not self.exit_points:
            return False, "No exit points defined"

        # Check for unreachable nodes
        reachable = self._get_reachable_nodes()
        unreachable = set(self.nodes.keys()) - reachable
        if unreachable:
            return False, f"Unreachable nodes: {unreachable}"

        # Check for cycles (in non-loop workflows)
        if self._has_cycles():
            # This might be intentional for loops
            pass

        return True, None

    def _get_reachable_nodes(self) -> Set[str]:
        """Get all reachable nodes from entry point."""
        if not self.entry_point:
            return set()

        reachable = set()
        to_visit = [self.entry_point]

        while to_visit:
            current = to_visit.pop()
            if current in reachable:
                continue

            reachable.add(current)

            # Find outgoing edges
            for edge in self.edges:
                if edge.from_node == current and edge.to_node not in reachable:
                    to_visit.append(edge.to_node)

        return reachable

    def _has_cycles(self) -> bool:
        """Check if graph has cycles."""
        visited = set()
        rec_stack = set()

        def has_cycle_util(node: str) -> bool:
            visited.add(node)
            rec_stack.add(node)

            # Check neighbors
            for edge in self.edges:
                if edge.from_node == node:
                    neighbor = edge.to_node
                    if neighbor not in visited:
                        if has_cycle_util(neighbor):
                            return True
                    elif neighbor in rec_stack:
                        return True

            rec_stack.remove(node)
            return False

        for node_id in self.nodes:
            if node_id not in visited:
                if has_cycle_util(node_id):
                    return True

        return False

    def get_next_nodes(self, current_node: str) -> List[str]:
        """Get the next nodes from current node."""
        next_nodes = []
        for edge in self.edges:
            if edge.from_node == current_node:
                next_nodes.append(edge.to_node)
        return next_nodes

    def to_dict(self) -> Dict[str, Any]:
        """Convert graph to dictionary for visualization."""
        return {
            "graph_id": str(self.graph_id),
            "name": self.name,
            "description": self.description,
            "nodes": [
                {
                    "id": node_id,
                    "type": node.node_type,
                    "name": node.name,
                    "description": node.description,
                }
                for node_id, node in self.nodes.items()
            ],
            "edges": [
                {
                    "id": str(edge.edge_id),
                    "from": edge.from_node,
                    "to": edge.to_node,
                    "label": edge.label or "",
                    "conditional": edge.condition is not None,
                }
                for edge in self.edges
            ],
            "entry_point": self.entry_point,
            "exit_points": list(self.exit_points),
        }


class ExecutionGraphBuilder:
    """
    Builder for creating execution graphs.
    """

    def __init__(self, name: str, description: Optional[str] = None):
        self.graph = ExecutionGraph(name=name, description=description)

    def add_task_node(
        self,
        node_id: str,
        name: str,
        handler: Callable,
        description: Optional[str] = None,
    ) -> "ExecutionGraphBuilder":
        """Add a task node."""
        self.graph.add_node(
            node_id=node_id,
            node_type=NodeType.TASK,
            name=name,
            handler=handler,
            description=description,
        )
        return self

    def add_decision_node(
        self,
        node_id: str,
        name: str,
        handler: Callable,
        description: Optional[str] = None,
    ) -> "ExecutionGraphBuilder":
        """Add a decision node."""
        self.graph.add_node(
            node_id=node_id,
            node_type=NodeType.DECISION,
            name=name,
            handler=handler,
            description=description,
        )
        return self

    def add_agent_node(
        self,
        node_id: str,
        name: str,
        agent_id: UUID,
        description: Optional[str] = None,
    ) -> "ExecutionGraphBuilder":
        """Add an agent node."""
        self.graph.add_node(
            node_id=node_id,
            node_type=NodeType.AGENT,
            name=name,
            agent_id=agent_id,
            description=description,
        )
        return self

    def add_human_node(
        self,
        node_id: str,
        name: str,
        description: Optional[str] = None,
    ) -> "ExecutionGraphBuilder":
        """Add a human-in-the-loop node."""
        self.graph.add_node(
            node_id=node_id,
            node_type=NodeType.HUMAN,
            name=name,
            description=description,
        )
        return self

    def add_parallel_node(
        self,
        node_id: str,
        name: str,
        description: Optional[str] = None,
    ) -> "ExecutionGraphBuilder":
        """Add a parallel execution node."""
        self.graph.add_node(
            node_id=node_id,
            node_type=NodeType.PARALLEL,
            name=name,
            description=description,
        )
        return self

    def connect(
        self,
        from_node: str,
        to_node: str,
        label: Optional[str] = None,
    ) -> "ExecutionGraphBuilder":
        """Connect two nodes with an edge."""
        self.graph.add_edge(from_node=from_node, to_node=to_node, label=label)
        return self

    def connect_conditional(
        self,
        from_node: str,
        to_node: str,
        condition: Callable,
        label: Optional[str] = None,
    ) -> "ExecutionGraphBuilder":
        """Connect two nodes with a conditional edge."""
        self.graph.add_edge(
            from_node=from_node,
            to_node=to_node,
            condition=condition,
            label=label,
        )
        return self

    def set_entry(self, node_id: str) -> "ExecutionGraphBuilder":
        """Set the entry point."""
        self.graph.set_entry_point(node_id)
        return self

    def set_exit(self, node_id: str) -> "ExecutionGraphBuilder":
        """Set an exit point."""
        self.graph.add_exit_point(node_id)
        return self

    def build(self) -> ExecutionGraph:
        """Build and validate the graph."""
        is_valid, error = self.graph.validate()
        if not is_valid:
            raise ValueError(f"Invalid graph: {error}")
        return self.graph

    def compile_to_langgraph(self) -> StateGraph:
        """Compile the execution graph to a LangGraph StateGraph."""
        # Create LangGraph workflow
        workflow = StateGraph(dict)

        # Add all nodes
        for node_id, node in self.graph.nodes.items():
            if node.handler:
                workflow.add_node(node_id, node.handler)

        # Set entry point
        if self.graph.entry_point:
            workflow.set_entry_point(self.graph.entry_point)

        # Add edges
        for edge in self.graph.edges:
            if edge.to_node == "END":
                workflow.add_edge(edge.from_node, END)
            elif edge.condition:
                # Conditional edge
                workflow.add_conditional_edges(
                    edge.from_node,
                    edge.condition,
                )
            else:
                # Regular edge
                workflow.add_edge(edge.from_node, edge.to_node)

        # Compile
        compiled = workflow.compile()
        self.graph.compiled_graph = compiled

        return compiled
