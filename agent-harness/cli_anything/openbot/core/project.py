"""OpenBot project/session state management."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


@dataclass
class AgentInfo:
    """Information about an agent in the workspace."""
    id: str
    name: str
    provider: str  # codex, claude, grok, opencode, etc.
    model: Optional[str] = None
    instructions: Optional[str] = None
    workspace_path: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    status: str = "idle"  # idle, running, waiting, error


@dataclass
class SessionState:
    """Persistent session state for OpenBot CLI."""
    session_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    agents: dict[str, AgentInfo] = field(default_factory=dict)
    active_agent_id: Optional[str] = None
    workspace_path: Optional[str] = None
    history: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize to JSON."""
        return json.dumps({
            "session_id": self.session_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "agents": {k: v.__dict__ for k, v in self.agents.items()},
            "active_agent_id": self.active_agent_id,
            "workspace_path": self.workspace_path,
            "history": self.history,
            "metadata": self.metadata,
        }, indent=2, ensure_ascii=False)

    @classmethod
    def from_json(cls, data: str) -> SessionState:
        """Deserialize from JSON."""
        obj = json.loads(data)
        state = cls(
            session_id=obj.get("session_id", str(uuid.uuid4())[:8]),
            created_at=obj.get("created_at", datetime.now().isoformat()),
            updated_at=obj.get("updated_at", datetime.now().isoformat()),
            active_agent_id=obj.get("active_agent_id"),
            workspace_path=obj.get("workspace_path"),
            history=obj.get("history", []),
            metadata=obj.get("metadata", {}),
        )
        for agent_id, agent_data in obj.get("agents", {}).items():
            state.agents[agent_id] = AgentInfo(**agent_data)
        return state

    def add_history(self, action: str, params: dict, result: dict):
        """Add entry to history."""
        self.history.append({
            "timestamp": datetime.now().isoformat(),
            "action": action,
            "params": params,
            "result": result,
        })
        self.updated_at = datetime.now().isoformat()


class ProjectManager:
    """Manages OpenBot project/session files."""

    def __init__(self, session_path: Optional[str] = None):
        if session_path:
            self.session_path = Path(session_path)
        else:
            self.session_path = Path.cwd() / ".openbot-cli.json"
        self._state: Optional[SessionState] = None

    @property
    def state(self) -> SessionState:
        if self._state is None:
            self._state = self.load()
        return self._state

    def load(self) -> SessionState:
        """Load session from file."""
        if self.session_path.exists():
            try:
                with open(self.session_path, "r", encoding="utf-8") as f:
                    return SessionState.from_json(f.read())
            except Exception:
                pass
        return SessionState()

    def save(self) -> None:
        """Save session to file."""
        if self._state:
            self._state.updated_at = datetime.now().isoformat()
            # Atomic write
            tmp_path = self.session_path.with_suffix(".tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(self._state.to_json())
            tmp_path.replace(self.session_path)

    def create_agent(
        self,
        name: str,
        provider: str,
        model: Optional[str] = None,
        instructions: Optional[str] = None,
        workspace_path: Optional[str] = None,
        auto_save: bool = True,
    ) -> AgentInfo:
        """Create a new agent."""
        agent_id = str(uuid.uuid4())[:8]
        agent = AgentInfo(
            id=agent_id,
            name=name,
            provider=provider,
            model=model,
            instructions=instructions,
            workspace_path=workspace_path,
        )
        self.state.agents[agent_id] = agent
        if self.state.active_agent_id is None:
            self.state.active_agent_id = agent_id
        if auto_save:
            self.save()
        return agent

    def get_agent(self, agent_id: str) -> Optional[AgentInfo]:
        """Get agent by ID."""
        return self.state.agents.get(agent_id)

    def list_agents(self) -> list[AgentInfo]:
        """List all agents."""
        return list(self.state.agents.values())

    def set_active_agent(self, agent_id: str) -> bool:
        """Set active agent."""
        if agent_id in self.state.agents:
            self.state.active_agent_id = agent_id
            self.save()
            return True
        return False

    def remove_agent(self, agent_id: str) -> bool:
        """Remove agent."""
        if agent_id in self.state.agents:
            del self.state.agents[agent_id]
            if self.state.active_agent_id == agent_id:
                self.state.active_agent_id = next(iter(self.state.agents), None)
            self.save()
            return True
        return False

    def update_agent(self, agent_id: str, **kwargs) -> Optional[AgentInfo]:
        """Update agent properties."""
        agent = self.state.agents.get(agent_id)
        if agent:
            for key, value in kwargs.items():
                if hasattr(agent, key):
                    setattr(agent, key, value)
            agent.updated_at = datetime.now().isoformat()
            self.save()
        return agent