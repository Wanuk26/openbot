"""CLI subprocess tests for cli-anything-openbot (real architecture).

Tests the actual CLI commands: server and dev automation.
"""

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
        assert "Server Mode" in result.stdout
        assert "Dev Automation" in result.stdout
        assert "server" in result.stdout
        assert "dev" in result.stdout
        assert "repl" in result.stdout

    def test_server_help(self):
        """Test server --help output."""
        cli = _resolve_cli()
        result = subprocess.run(
            [cli, "server", "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        assert "Server Mode" in result.stdout
        assert "server-start" in result.stdout
        assert "server-stop" in result.stdout
        assert "server-status" in result.stdout
        assert "server-login-start" in result.stdout

    def test_dev_help(self):
        """Test dev --help output."""
        cli = _resolve_cli()
        result = subprocess.run(
            [cli, "dev", "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        assert "Dev Automation" in result.stdout
        assert "dev-instances" in result.stdout
        assert "dev-pages" in result.stdout
        assert "dev-click" in result.stdout
        assert "dev-type" in result.stdout

    def test_server_status_json(self):
        """Test server status with --json (graceful error when server not running)."""
        cli = _resolve_cli()
        result = subprocess.run(
            [cli, "--json", "server", "server-status"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        # Should return error gracefully in JSON format
        assert result.returncode != 0
        data = json.loads(result.stdout)
        assert "error" in data
        assert isinstance(data["error"], str)

    def test_server_start_stop_json(self):
        """Test server start/stop with --json (should fail gracefully without OpenBot)."""
        cli = _resolve_cli()
        with tempfile.TemporaryDirectory() as tmpdir:
            # Start server (will likely fail without OpenBot installed)
            result = subprocess.run(
                [cli, "--json", "server", "server-start", "--port", "0"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            # Should fail gracefully with error, not crash
            assert result.returncode != 0
            data = json.loads(result.stdout)
            assert "error" in data

    def test_dev_instances_json(self):
        """Test dev instances with --json (should fail gracefully without dev instance)."""
        cli = _resolve_cli()
        result = subprocess.run(
            [cli, "--json", "dev", "dev-instances"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        # Should fail gracefully with error (no dev instance running)
        assert result.returncode != 0
        data = json.loads(result.stdout)
        assert "error" in data

    def test_dev_pages_json(self):
        """Test dev pages with --json."""
        cli = _resolve_cli()
        result = subprocess.run(
            [cli, "--json", "dev", "dev-pages"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode != 0
        data = json.loads(result.stdout)
        assert "error" in data

    def test_dry_run(self):
        """Test --dry-run flag (no-op in this architecture)."""
        cli = _resolve_cli()
        with tempfile.TemporaryDirectory() as tmpdir:
            session_file = Path(tmpdir) / "test-session.json"
            # Create a session file (no-op)
            result = subprocess.run(
                [cli, "--dry-run", "--session", str(session_file), "server", "server-status"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            # dry-run is no-op but command still runs and fails gracefully
            assert result.returncode != 0
            # Error goes to stderr, not stdout for dry-run
            if result.stdout.strip():
                data = json.loads(result.stdout)
                assert "error" in data
            else:
                # Error on stderr
                assert "error" in result.stderr.lower() or "request failed" in result.stderr.lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])