"""Unit tests for cli-anything-openbot core modules."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from cli_anything.openbot.core.project import AgentInfo, ProjectManager, SessionState


class TestAgentInfo:
    """Tests for AgentInfo dataclass."""

    def test_create_agent(self):
        agent = AgentInfo(
            id="test123",
            name="Test Agent",
            provider="codex",
            model="gpt-4",
            instructions="Be helpful",
        )
        assert agent.id == "test123"
        assert agent.name == "Test Agent"
        assert agent.provider == "codex"
        assert agent.model == "gpt-4"
        assert agent.instructions == "Be helpful"
        assert agent.status == "idle"

    def test_agent_defaults(self):
        agent = AgentInfo(id="test", name="Test", provider="claude")
        assert agent.model is None
        assert agent.instructions is None
        assert agent.workspace_path is None
        assert agent.status == "idle"


class TestSessionState:
    """Tests for SessionState serialization."""

    def test_empty_session(self):
        state = SessionState()
        assert state.session_id is not None
        assert len(state.agents) == 0
        assert state.active_agent_id is None
        assert state.workspace_path is None
        assert len(state.history) == 0

    def test_session_to_json(self):
        state = SessionState(session_id="sess123")
        agent = AgentInfo(id="a1", name="Agent 1", provider="codex")
        state.agents["a1"] = agent
        state.active_agent_id = "a1"
        state.workspace_path = "/tmp/workspace"
        state.add_history("create_agent", {"name": "Agent 1"}, {"id": "a1"})

        json_str = state.to_json()
        data = json.loads(json_str)

        assert data["session_id"] == "sess123"
        assert data["active_agent_id"] == "a1"
        assert data["workspace_path"] == "/tmp/workspace"
        assert len(data["agents"]) == 1
        assert data["agents"]["a1"]["name"] == "Agent 1"
        assert len(data["history"]) == 1

    def test_session_from_json(self):
        json_str = json.dumps({
            "session_id": "sess456",
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T01:00:00",
            "agents": {
                "a1": {
                    "id": "a1",
                    "name": "Agent 1",
                    "provider": "codex",
                    "model": "gpt-4",
                    "instructions": "Test",
                    "workspace_path": None,
                    "created_at": "2024-01-01T00:00:00",
                    "updated_at": "2024-01-01T00:00:00",
                    "status": "idle",
                }
            },
            "active_agent_id": "a1",
            "workspace_path": "/tmp/ws",
            "history": [],
            "metadata": {},
        })

        state = SessionState.from_json(json_str)

        assert state.session_id == "sess456"
        assert state.active_agent_id == "a1"
        assert state.workspace_path == "/tmp/ws"
        assert "a1" in state.agents
        assert state.agents["a1"].name == "Agent 1"
        assert state.agents["a1"].model == "gpt-4"

    def test_add_history(self):
        state = SessionState()
        state.add_history("test_action", {"param": "value"}, {"result": "ok"})

        assert len(state.history) == 1
        entry = state.history[0]
        assert entry["action"] == "test_action"
        assert entry["params"]["param"] == "value"
        assert entry["result"]["result"] == "ok"
        assert "timestamp" in entry


class TestProjectManager:
    """Tests for ProjectManager."""

    def test_load_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            session_path = Path(tmpdir) / "session.json"
            pm = ProjectManager(str(session_path))
            state = pm.state

            assert state.session_id is not None
            assert len(state.agents) == 0

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            session_path = Path(tmpdir) / "session.json"
            pm = ProjectManager(str(session_path))

            agent = pm.create_agent("Test Agent", "codex", model="gpt-4")
            pm.save()

            # Load new manager
            pm2 = ProjectManager(str(session_path))
            state = pm2.state

            assert len(state.agents) == 1
            assert state.agents[agent.id].name == "Test Agent"
            assert state.agents[agent.id].model == "gpt-4"
            assert state.active_agent_id == agent.id

    def test_create_agent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            session_path = Path(tmpdir) / "session.json"
            pm = ProjectManager(str(session_path))

            agent = pm.create_agent("Test", "claude", model="sonnet", instructions="Help")
            assert agent.name == "Test"
            assert agent.provider == "claude"
            assert agent.model == "sonnet"
            assert agent.instructions == "Help"
            assert pm.state.active_agent_id == agent.id

    def test_list_agents(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            session_path = Path(tmpdir) / "session.json"
            pm = ProjectManager(str(session_path))

            pm.create_agent("Agent 1", "codex")
            pm.create_agent("Agent 2", "claude")

            agents = pm.list_agents()
            assert len(agents) == 2
            names = {a.name for a in agents}
            assert names == {"Agent 1", "Agent 2"}

    def test_get_agent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            session_path = Path(tmpdir) / "session.json"
            pm = ProjectManager(str(session_path))

            agent = pm.create_agent("Test", "codex")
            found = pm.get_agent(agent.id)
            assert found is not None
            assert found.name == "Test"

            not_found = pm.get_agent("nonexistent")
            assert not_found is None

    def test_set_active_agent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            session_path = Path(tmpdir) / "session.json"
            pm = ProjectManager(str(session_path))

            a1 = pm.create_agent("Agent 1", "codex")
            a2 = pm.create_agent("Agent 2", "claude")

            assert pm.set_active_agent(a2.id)
            assert pm.state.active_agent_id == a2.id

            assert not pm.set_active_agent("nonexistent")

    def test_remove_agent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            session_path = Path(tmpdir) / "session.json"
            pm = ProjectManager(str(session_path))

            a1 = pm.create_agent("Agent 1", "codex")
            a2 = pm.create_agent("Agent 2", "claude")

            assert pm.remove_agent(a1.id)
            assert len(pm.state.agents) == 1
            assert pm.state.agents[a2.id].name == "Agent 2"
            # Active agent should switch
            assert pm.state.active_agent_id == a2.id

            assert not pm.remove_agent("nonexistent")

    def test_update_agent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            session_path = Path(tmpdir) / "session.json"
            pm = ProjectManager(str(session_path))

            agent = pm.create_agent("Test", "codex")
            updated = pm.update_agent(agent.id, model="gpt-4-turbo", status="running")

            assert updated is not None
            assert updated.model == "gpt-4-turbo"
            assert updated.status == "running"
            # Original agent in state should also be updated
            assert pm.state.agents[agent.id].model == "gpt-4-turbo"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])