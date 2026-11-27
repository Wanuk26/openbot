"""End-to-end tests for cli-anything-openbot with real OpenBot backend.

These tests require OpenBot to be installed and FUSE available.
They are skipped if OpenBot is not available.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest


def _resolve_cli() -> str:
    """Resolve the CLI executable path."""
    cli_path = shutil.which("cli-anything-openbot")
    if not cli_path:
        pytest.skip("cli-anything-openbot not installed in PATH")
    return cli_path


def _openbot_available() -> bool:
    """Check if OpenBot binary is available and executable."""
    path = shutil.which("openbot")
    if not path:
        return False
    try:
        result = subprocess.run(
            [path, "--version"],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except Exception:
        return False


def _fuse_available() -> bool:
    """Check if FUSE is available."""
    return Path("/dev/fuse").exists()


@pytest.mark.skipif(
    not _openbot_available(),
    reason="OpenBot binary not installed or not executable",
)
@pytest.mark.skipif(
    not _fuse_available(),
    reason="FUSE not available (/dev/fuse missing)",
)
class TestFullE2E:
    """Full end-to-end tests with real OpenBot backend."""

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        """Setup and teardown for each test."""
        self.cli = _resolve_cli()
        self.workspace = Path("/tmp/openbot-e2e-test")
        self.workspace.mkdir(exist_ok=True)
        self.session_file = self.workspace / "session.json"
        self.backend_process = None
        yield
        # Teardown
        self._stop_server()
        # Cleanup
        import shutil as sh
        if self.workspace.exists():
            sh.rmtree(self.workspace)

    def _run_cli(self, args: list[str], json_output: bool = True) -> subprocess.CompletedProcess:
        """Run CLI command and return result."""
        cmd = [self.cli]
        if json_output:
            cmd.append("--json")
        cmd.extend(["--session", str(self.session_file)])
        if self.workspace:
            cmd.extend(["--workspace", str(self.workspace)])
        cmd.extend(args)
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def _start_server(self, port: int = 0) -> dict:
        """Start OpenBot server."""
        result = self._run_cli(["server", "start", "--port", str(port)])
        assert result.returncode == 0, f"Server start failed: {result.stderr}"
        data = json.loads(result.stdout)
        assert data.get("status") == "started"
        assert "pid" in data
        self.server_pid = data["pid"]
        return data

    def _stop_server(self) -> None:
        """Stop OpenBot server if running."""
        if hasattr(self, "server_pid") and self.server_pid:
            try:
                result = self._run_cli(["server", "stop"])
                if result.returncode == 0:
                    data = json.loads(result.stdout)
                    assert data.get("status") == "stopped"
            except Exception:
                pass
            self.server_pid = None

    def test_server_status_available(self):
        """Test that server status returns available: true when OpenBot is installed."""
        result = self._run_cli(["server", "status"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert data.get("available") is True, "Expected available: true when OpenBot is installed"

    def test_server_start_stop_cycle(self):
        """Test full server start/stop cycle."""
        # Start server
        start_result = self._run_cli(["server", "start", "--port", "0"])
        assert start_result.returncode == 0, f"Start failed: {start_result.stderr}"
        start_data = json.loads(start_result.stdout)
        assert start_data.get("status") == "started"
        pid = start_data.get("pid")
        assert pid is not None and pid > 0

        # Wait for server to be ready
        time.sleep(3)

        # Check status
        status_result = self._run_cli(["server", "status"])
        assert status_result.returncode == 0
        status_data = json.loads(status_result.stdout)
        assert status_data.get("available") is True

        # Stop server
        stop_result = self._run_cli(["server", "stop"])
        assert stop_result.returncode == 0, f"Stop failed: {stop_result.stderr}"
        stop_data = json.loads(stop_result.stdout)
        assert stop_data.get("status") == "stopped"

    def test_create_agent_real(self):
        """Test creating a real agent via ACP."""
        # Start server
        self._start_server()

        # Wait for server
        time.sleep(3)

        # Create agent
        result = self._run_cli(["agent", "create", "e2e-test-agent", "codex", "--model", "gpt-4"])
        assert result.returncode == 0, f"Agent create failed: {result.stderr}"
        data = json.loads(result.stdout)
        assert "id" in data
        assert data["name"] == "e2e-test-agent"
        assert data["provider"] == "codex"
        assert data["model"] == "gpt-4"

        agent_id = data["id"]

        # Verify agent exists
        list_result = self._run_cli(["agent", "list"])
        assert list_result.returncode == 0
        list_data = json.loads(list_result.stdout)
        agents = list_data.get("agents", [])
        assert len(agents) >= 1
        agent = next((a for a in agents if a["id"] == agent_id), None)
        assert agent is not None
        assert agent["name"] == "e2e-test-agent"

    def test_send_message_real_acp(self):
        """Test sending a real message via ACP to OpenBot agent."""
        # Start server
        self._start_server()

        # Wait for server
        time.sleep(5)

        # Create agent
        create_result = self._run_cli(["agent", "create", "acp-test-agent", "codex", "--model", "gpt-4"])
        assert create_result.returncode == 0
        create_data = json.loads(create_result.stdout)
        agent_id = create_data["id"]

        # Send message via ACP
        message = "Reply with exactly: ACP_TEST_OK"
        result = self._run_cli(["agent", "message", agent_id, message])
        assert result.returncode == 0, f"Message send failed: {result.stderr}"

        # Parse response - should contain ACP response
        response = json.loads(result.stdout)
        # The response structure depends on OpenBot's ACP implementation
        # At minimum, it should not be an error
        assert "error" not in response or response.get("error") is None

    def test_full_workflow(self):
        """Test complete workflow: server -> agent -> message -> session persist."""
        # Start server
        self._start_server()
        time.sleep(3)

        # Create multiple agents
        agents = []
        for name, provider in [("agent1", "codex"), ("agent2", "claude")]:
            result = self._run_cli(["agent", "create", name, provider])
            assert result.returncode == 0
            data = json.loads(result.stdout)
            agents.append(data)

        # Verify both agents listed
        list_result = self._run_cli(["agent", "list"])
        assert list_result.returncode == 0
        list_data = json.loads(list_result.stdout)
        assert len(list_data.get("agents", [])) >= 2

        # Activate first agent
        activate_result = self._run_cli(["agent", "activate", agents[0]["id"]])
        assert activate_result.returncode == 0

        # Send message to activated agent
        msg_result = self._run_cli(["agent", "message", agents[0]["id"], "Test message for E2E"])
        assert msg_result.returncode == 0

        # Check session info
        session_result = self._run_cli(["session", "info"])
        assert session_result.returncode == 0
        session_data = json.loads(session_result.stdout)
        assert session_data.get("agent_count") >= 2
        assert session_data.get("active_agent") == agents[0]["id"]

        # Save session explicitly
        save_result = self._run_cli(["session", "save"])
        assert save_result.returncode == 0
        save_data = json.loads(save_result.stdout)
        assert save_data.get("saved") is True

        # Verify session file exists and has data
        assert self.session_file.exists()
        with open(self.session_file) as f:
            session_content = json.load(f)
        assert len(session_content.get("agents", {})) >= 2
        assert len(session_content.get("history", [])) >= 1

        # Stop server
        stop_result = self._run_cli(["server", "stop"])
        assert stop_result.returncode == 0


@pytest.mark.skipif(
    not _openbot_available(),
    reason="OpenBot binary not installed",
)
@pytest.mark.skipif(
    not _fuse_available(),
    reason="FUSE not available",
)
def test_smoke_cli_help():
    """Quick smoke test: CLI help works."""
    cli = _resolve_cli()
    result = subprocess.run([cli, "--help"], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0
    assert "OpenBot CLI" in result.stdout


@pytest.mark.skipif(
    not _openbot_available(),
    reason="OpenBot binary not installed",
)
@pytest.mark.skipif(
    not _fuse_available(),
    reason="FUSE not available",
)
def test_smoke_server_status():
    """Quick smoke test: server status returns available true."""
    cli = _resolve_cli()
    result = subprocess.run(
        [cli, "--json", "server", "status"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data.get("available") is True


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])