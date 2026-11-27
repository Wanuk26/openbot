"""CLI subprocess tests for cli-anything-openbot."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


def _resolve_cli() -> str:
    """Resolve the CLI executable path."""
    cli_path = shutil.which("cli-anything-openbot")
    if not cli_path:
        pytest.skip("cli-anything-openbot not installed in PATH")
    return cli_path


class TestCLISubprocess:
    """Test the installed CLI via subprocess."""

    def test_help(self):
        """Test --help output."""
        cli = _resolve_cli()
        result = subprocess.run(
            [cli, "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        assert "OpenBot CLI" in result.stdout
        assert "agent" in result.stdout
        assert "session" in result.stdout
        assert "server" in result.stdout
        assert "workspace" in result.stdout

    def test_agent_create_json(self):
        """Test agent create with --json."""
        cli = _resolve_cli()
        with tempfile.TemporaryDirectory() as tmpdir:
            session_file = Path(tmpdir) / "test-session.json"
            result = subprocess.run(
                [cli, "--json", "--session", str(session_file), "agent", "create", "test-agent", "codex", "--model", "gpt-4"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert result.returncode == 0
            data = json.loads(result.stdout)
            assert data["name"] == "test-agent"
            assert data["provider"] == "codex"
            assert data["model"] == "gpt-4"
            assert "id" in data

    def test_agent_list_json(self):
        """Test agent list with --json."""
        cli = _resolve_cli()
        with tempfile.TemporaryDirectory() as tmpdir:
            session_file = Path(tmpdir) / "test-session.json"
            # Create an agent first
            subprocess.run(
                [cli, "--session", str(session_file), "agent", "create", "test-agent", "claude"],
                capture_output=True,
                timeout=10,
            )
            # List agents
            result = subprocess.run(
                [cli, "--json", "--session", str(session_file), "agent", "list"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert result.returncode == 0
            data = json.loads(result.stdout)
            assert "agents" in data
            assert len(data["agents"]) >= 1
            agent = data["agents"][0]
            assert agent["name"] == "test-agent"
            assert agent["provider"] == "claude"

    def test_session_info_json(self):
        """Test session info with --json."""
        cli = _resolve_cli()
        with tempfile.TemporaryDirectory() as tmpdir:
            session_file = Path(tmpdir) / "test-session.json"
            subprocess.run(
                [cli, "--session", str(session_file), "agent", "create", "test-agent", "codex"],
                capture_output=True,
                timeout=10,
            )
            result = subprocess.run(
                [cli, "--json", "--session", str(session_file), "session", "info"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert result.returncode == 0
            data = json.loads(result.stdout)
            assert "session_id" in data
            assert "agent_count" in data
            assert data["agent_count"] >= 1

    def test_session_save_json(self):
        """Test session save with --json."""
        cli = _resolve_cli()
        with tempfile.TemporaryDirectory() as tmpdir:
            session_file = Path(tmpdir) / "test-session.json"
            subprocess.run(
                [cli, "--session", str(session_file), "agent", "create", "test-agent", "codex"],
                capture_output=True,
                timeout=10,
            )
            result = subprocess.run(
                [cli, "--json", "--session", str(session_file), "session", "save"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert result.returncode == 0
            data = json.loads(result.stdout)
            assert data["saved"] is True
            assert "path" in data

    def test_workspace_set_get_json(self):
        """Test workspace set/get with --json."""
        cli = _resolve_cli()
        with tempfile.TemporaryDirectory() as tmpdir:
            session_file = Path(tmpdir) / "test-session.json"
            workspace_dir = Path(tmpdir) / "workspace"
            workspace_dir.mkdir()
            result = subprocess.run(
                [cli, "--json", "--session", str(session_file), "workspace", "set", str(workspace_dir)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert result.returncode == 0
            data = json.loads(result.stdout)
            assert data["workspace"] == str(workspace_dir)

            result = subprocess.run(
                [cli, "--json", "--session", str(session_file), "workspace", "get"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert result.returncode == 0
            data = json.loads(result.stdout)
            assert data["workspace"] == str(workspace_dir)

    def test_server_status_json(self):
        """Test server status with --json."""
        cli = _resolve_cli()
        result = subprocess.run(
            [cli, "--json", "server", "status"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert "available" in data
        # On this system, OpenBot is not installed, so available should be True (backend found)
        # but the actual OpenBot executable won't be found - that's OK for this test

    def test_dry_run(self):
        """Test --dry-run flag prevents saving."""
        cli = _resolve_cli()
        with tempfile.TemporaryDirectory() as tmpdir:
            session_file = Path(tmpdir) / "test-session.json"
            # Create agent with dry-run
            result = subprocess.run(
                [cli, "--dry-run", "--session", str(session_file), "agent", "create", "dry-agent", "codex"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert result.returncode == 0
            # Session file should not exist or be empty
            if session_file.exists():
                content = session_file.read_text()
                data = json.loads(content)
                # Should not have the dry-run agent
                assert len(data.get("agents", {})) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])