"""OpenBot backend integration — real architecture: Server Mode (Unix socket HTTP) + Dev Automation (CDP).

OpenBot does NOT expose an ACP server. It is an ACP CLIENT (connects to Codex, Claude, etc.).
It provides:
1. Server Mode (OPENBOT_SERVER=1) — Unix socket HTTP API for hosted server setup
2. Dev Automation (scripts/dev-automation/cli.ts) — CDP-based browser automation
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional


class OpenBotBackendError(Exception):
    """Base error for OpenBot backend."""
    pass


class OpenBotNotFoundError(OpenBotBackendError):
    """OpenBot executable not found."""
    pass


class ServerModeError(OpenBotBackendError):
    """Server mode operation failed."""
    pass


class DevAutomationError(OpenBotBackendError):
    """Dev automation operation failed."""
    pass


def find_openbot() -> str:
    """Find OpenBot executable or bun script entry point."""
    # Check for bun script first (source mode)
    repo_root = Path(__file__).resolve().parents[4]  # openbot repo root
    dev_auto_script = repo_root / "scripts" / "dev-automation" / "cli.ts"
    if dev_auto_script.exists():
        return f"bun:{dev_auto_script}"
    
    # Check for installed binary
    candidates = [
        shutil.which("openbot"),
        os.path.expanduser("~/.local/bin/openbot"),
        "/usr/local/bin/openbot",
        "/opt/openbot/openbot",
    ]
    
    home = Path.home()
    appimages = list(home.glob("OpenBot-*.AppImage"))
    if appimages:
        candidates.insert(0, str(appimages[0]))
    
    for candidate in candidates:
        if candidate and (Path(candidate).exists() if os.path.isabs(candidate) else shutil.which(candidate)):
            return candidate
    
    raise OpenBotNotFoundError(
        "OpenBot not found. Install from source: git clone https://github.com/nightly-labs/openbot && cd openbot && bun install\n"
        "Or run: curl -fsSL https://raw.githubusercontent.com/nightly-labs/openbot/main/scripts/install-server.sh | sudo bash"
    )


def verify_openbot_executable(path: str) -> bool:
    """Verify OpenBot executable exists and can run --version or bun script."""
    if not path:
        return False
    try:
        if path.startswith("bun:"):
            # bun script - verify bun exists and script exists
            script_path = path[4:]
            return shutil.which("bun") is not None and Path(script_path).exists()
        p = Path(path)
        if not p.exists() or not p.is_file():
            return False
        result = subprocess.run(
            [path, "--version"],
            capture_output=True,
            timeout=5,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


class ServerModeClient:
    """Client for OpenBot Server Mode (OPENBOT_SERVER=1) — Unix socket HTTP API."""
    
    def __init__(self, openbot_path: str, runtime_dir: Optional[str] = None):
        self.openbot_path = openbot_path
        self.runtime_dir = runtime_dir or os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        self.socket_path = Path(self.runtime_dir) / "control.sock"
        self._server_process: Optional[subprocess.Popen] = None
    
    def is_available(self) -> bool:
        """Check if server mode can run (Linux + runtime dir)."""
        if sys.platform != "linux":
            return False
        return Path(self.runtime_dir).exists() and os.access(self.runtime_dir, os.W_OK)
    
    def start_server(self, setup_page_port: Optional[int] = None) -> dict[str, Any]:
        """Start OpenBot in server mode (headless)."""
        if not self.openbot_path:
            raise OpenBotNotFoundError("OpenBot not found")
        
        env = os.environ.copy()
        env["OPENBOT_SERVER"] = "1"
        env["XDG_RUNTIME_DIR"] = self.runtime_dir
        if setup_page_port:
            env["OPENBOT_SETUP_PAGE_PORT"] = str(setup_page_port)
        
        if self.openbot_path.startswith("bun:"):
            script_path = self.openbot_path[4:]
            cmd = ["bun", "run", script_path]
        else:
            cmd = [self.openbot_path]
        
        self._server_process = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        
        # Wait for socket to appear
        for _ in range(30):
            if self.socket_path.exists():
                break
            time.sleep(0.1)
        else:
            self.stop_server()
            raise ServerModeError("Control socket did not appear")
        
        return {
            "status": "started",
            "pid": self._server_process.pid,
            "socket": str(self.socket_path),
        }
    
    def stop_server(self) -> dict[str, Any]:
        """Stop OpenBot server."""
        if self._server_process:
            self._server_process.terminate()
            try:
                self._server_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._server_process.kill()
                self._server_process.wait()
            return {"status": "stopped"}
        return {"status": "not_running"}
    
    def _request(self, method: str, path: str, body: dict = None) -> dict[str, Any]:
        """Make HTTP request via Unix socket using curl."""
        socket = str(self.socket_path)
        url = f"http://unix:{socket}{path}"
        
        cmd = ["curl", "-s", "-X", method, url]
        if body:
            cmd.extend(["-H", "Content-Type: application/x-www-form-urlencoded", "-d", "&".join(f"{k}={v}" for k, v in body.items())])
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            raise ServerModeError(f"Request failed: {result.stderr}")
        
        # Parse key=value response format
        lines = result.stdout.strip().split("\n")
        resp = {}
        for line in lines:
            if "=" in line:
                k, v = line.split("=", 1)
                resp[k] = v
        return resp
    
    def status(self) -> dict[str, Any]:
        """GET /v1/status"""
        return self._request("GET", "/v1/status")
    
    def login_start(self, email: str, name: Optional[str] = None) -> dict[str, Any]:
        """POST /v1/login/start"""
        body = {"email": email}
        if name:
            body["name"] = name
        return self._request("POST", "/v1/login/start", body)
    
    def login_verify(self, challenge: str, code: str, name: Optional[str] = None) -> dict[str, Any]:
        """POST /v1/login/verify"""
        body = {"challenge": challenge, "code": code}
        if name:
            body["name"] = name
        return self._request("POST", "/v1/login/verify", body)
    
    def login_claim(self, claim: str, name: Optional[str] = None) -> dict[str, Any]:
        """POST /v1/login/claim"""
        body = {"claim": claim}
        if name:
            body["name"] = name
        return self._request("POST", "/v1/login/claim", body)
    
    def set_name(self, name: str) -> dict[str, Any]:
        """POST /v1/name"""
        return self._request("POST", "/v1/name", {"name": name})
    
    def mobile_connect(self) -> dict[str, Any]:
        """POST /v1/mobile-connect"""
        return self._request("POST", "/v1/mobile-connect", {})
    
    def logout(self) -> dict[str, Any]:
        """POST /v1/logout"""
        return self._request("POST", "/v1/logout", {})


class DevAutomationClient:
    """Client for OpenBot Dev Automation (scripts/dev-automation/cli.ts) — CDP-based."""
    
    def __init__(self, openbot_path: str):
        self.openbot_path = openbot_path
    
    def _run(self, args: list[str]) -> dict[str, Any]:
        """Run dev-automation command."""
        if self.openbot_path.startswith("bun:"):
            script_path = self.openbot_path[4:]
            cmd = ["bun", "run", script_path] + args
        else:
            # For binary, would need dev-automation bundled - not typical
            raise OpenBotBackendError("Dev automation requires source mode (bun)")
        
        env = os.environ.copy()
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
        if result.returncode != 0:
            raise DevAutomationError(f"Command failed: {result.stderr}")
        
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            return {"raw": result.stdout}
    
    def instances(self) -> dict[str, Any]:
        """List dev instances."""
        return self._run(["instances"])
    
    def pages(self, instance: Optional[str] = None, port: Optional[int] = None) -> dict[str, Any]:
        """List pages in instance."""
        args = ["pages"]
        if instance:
            args.extend(["--instance", instance])
        if port:
            args.extend(["--port", str(port)])
        return self._run(args)
    
    def snapshot(self, instance: Optional[str] = None, port: Optional[int] = None, wait_for: Optional[str] = None) -> dict[str, Any]:
        """Take page snapshot."""
        args = ["snapshot"]
        if instance:
            args.extend(["--instance", instance])
        if port:
            args.extend(["--port", str(port)])
        if wait_for:
            args.extend(["--wait-for", wait_for])
        return self._run(args)
    
    def click(self, role: str, name: str, instance: Optional[str] = None, port: Optional[int] = None, 
              wait_for: Optional[str] = None, exact: bool = False, allow_mutations: bool = False) -> dict[str, Any]:
        """Click element by role."""
        args = ["click", "--role", role, "--name", name]
        if instance:
            args.extend(["--instance", instance])
        if port:
            args.extend(["--port", str(port)])
        if wait_for:
            args.extend(["--wait-for", wait_for])
        if exact:
            args.append("--exact")
        if allow_mutations:
            args.append("--allow-mutations")
        return self._run(args)
    
    def type_text(self, role: str, name: str, text: str, instance: Optional[str] = None, port: Optional[int] = None,
                  wait_for: Optional[str] = None, exact: bool = False, submit: bool = False, 
                  allow_mutations: bool = False) -> dict[str, Any]:
        """Type text into element."""
        args = ["type", "--role", role, "--name", name, "--text", text]
        if instance:
            args.extend(["--instance", instance])
        if port:
            args.extend(["--port", str(port)])
        if wait_for:
            args.extend(["--wait-for", wait_for])
        if exact:
            args.append("--exact")
        if submit:
            args.append("--submit")
        if allow_mutations:
            args.append("--allow-mutations")
        return self._run(args)
    
    def screenshot(self, instance: Optional[str] = None, port: Optional[int] = None, 
                   wait_for: Optional[str] = None, out: Optional[str] = None) -> dict[str, Any]:
        """Take screenshot."""
        args = ["screenshot"]
        if instance:
            args.extend(["--instance", instance])
        if port:
            args.extend(["--port", str(port)])
        if wait_for:
            args.extend(["--wait-for", wait_for])
        if out:
            args.extend(["--out", out])
        return self._run(args)
    
    def record(self, instance: Optional[str] = None, port: Optional[int] = None,
               wait_for: Optional[str] = None, duration: int = 60000, out: Optional[str] = None) -> dict[str, Any]:
        """Record video."""
        args = ["record", "--duration", str(duration)]
        if instance:
            args.extend(["--instance", instance])
        if port:
            args.extend(["--port", str(port)])
        if wait_for:
            args.extend(["--wait-for", wait_for])
        if out:
            args.extend(["--out", out])
        return self._run(args)
    
    def cpu_profile(self, instance: Optional[str] = None, port: Optional[int] = None,
                    duration: int = 60000, interval: int = 5000, label: str = "run",
                    compare: Optional[str] = None, out: Optional[str] = None) -> dict[str, Any]:
        """Profile CPU."""
        args = ["cpu", "--duration", str(duration), "--interval", str(interval), "--label", label]
        if instance:
            args.extend(["--instance", instance])
        if port:
            args.extend(["--port", str(port)])
        if compare:
            args.extend(["--compare", compare])
        if out:
            args.extend(["--out", out])
        return self._run(args)
    
    def memory_profile(self, instance: Optional[str] = None, port: Optional[int] = None,
                       label: str = "run", heap_snapshot: Optional[str] = None, 
                       out: Optional[str] = None) -> dict[str, Any]:
        """Profile memory."""
        args = ["memory", "--label", label]
        if instance:
            args.extend(["--instance", instance])
        if port:
            args.extend(["--port", str(port)])
        if heap_snapshot:
            args.extend(["--heap-snapshot", heap_snapshot])
        if out:
            args.extend(["--out", out])
        return self._run(args)


class OpenBotBackend:
    """High-level OpenBot backend combining Server Mode + Dev Automation."""
    
    def __init__(self, openbot_path: Optional[str] = None):
        self.openbot_path = openbot_path or find_openbot()
        self._server: Optional[ServerModeClient] = None
        self._dev_auto: Optional[DevAutomationClient] = None
    
    def is_available(self) -> bool:
        """Check if OpenBot is available."""
        return verify_openbot_executable(self.openbot_path)
    
    def get_server_client(self) -> ServerModeClient:
        """Get or create Server Mode client."""
        if self._server is None:
            self._server = ServerModeClient(self.openbot_path)
        return self._server
    
    def get_dev_automation_client(self) -> DevAutomationClient:
        """Get or create Dev Automation client."""
        if self._dev_auto is None:
            self._dev_auto = DevAutomationClient(self.openbot_path)
        return self._dev_auto
    
    # Server Mode operations
    def server_start(self, setup_page_port: Optional[int] = None) -> dict[str, Any]:
        """Start Server Mode."""
        server = self.get_server_client()
        if not server.is_available():
            raise ServerModeError("Server mode requires Linux with XDG_RUNTIME_DIR")
        return server.start_server(setup_page_port)
    
    def server_stop(self) -> dict[str, Any]:
        """Stop Server Mode."""
        if self._server:
            return self._server.stop_server()
        return {"status": "not_running"}
    
    def server_status(self) -> dict[str, Any]:
        """Get Server Mode status."""
        server = self.get_server_client()
        return server.status()
    
    def server_login_start(self, email: str, name: Optional[str] = None) -> dict[str, Any]:
        """Start login flow."""
        server = self.get_server_client()
        return server.login_start(email, name)
    
    def server_login_verify(self, challenge: str, code: str, name: Optional[str] = None) -> dict[str, Any]:
        """Verify login code."""
        server = self.get_server_client()
        return server.login_verify(challenge, code, name)
    
    def server_login_claim(self, claim: str, name: Optional[str] = None) -> dict[str, Any]:
        """Claim login with server claim."""
        server = self.get_server_client()
        return server.login_claim(claim, name)
    
    def server_set_name(self, name: str) -> dict[str, Any]:
        """Set server name."""
        server = self.get_server_client()
        return server.set_name(name)
    
    def server_mobile_connect(self) -> dict[str, Any]:
        """Create mobile connect QR."""
        server = self.get_server_client()
        return server.mobile_connect()
    
    def server_logout(self) -> dict[str, Any]:
        """Logout."""
        server = self.get_server_client()
        return server.logout()
    
    # Dev Automation operations
    def dev_instances(self) -> dict[str, Any]:
        """List dev instances."""
        return self.get_dev_automation_client().instances()
    
    def dev_pages(self, instance: Optional[str] = None, port: Optional[int] = None) -> dict[str, Any]:
        """List pages."""
        return self.get_dev_automation_client().pages(instance, port)
    
    def dev_snapshot(self, instance: Optional[str] = None, port: Optional[int] = None, wait_for: Optional[str] = None) -> dict[str, Any]:
        """Take page snapshot."""
        return self.get_dev_automation_client().snapshot(instance, port, wait_for)
    
    def dev_click(self, role: str, name: str, instance: Optional[str] = None, port: Optional[int] = None,
                  wait_for: Optional[str] = None, exact: bool = False, allow_mutations: bool = False) -> dict[str, Any]:
        """Click element."""
        return self.get_dev_automation_client().click(role, name, instance, port, wait_for, exact, allow_mutations)
    
    def dev_type(self, role: str, name: str, text: str, instance: Optional[str] = None, port: Optional[int] = None,
                 wait_for: Optional[str] = None, exact: bool = False, submit: bool = False, allow_mutations: bool = False) -> dict[str, Any]:
        """Type text."""
        return self.get_dev_automation_client().type_text(role, name, text, instance, port, wait_for, exact, submit, allow_mutations)
    
    def dev_screenshot(self, instance: Optional[str] = None, port: Optional[int] = None, 
                       wait_for: Optional[str] = None, out: Optional[str] = None) -> dict[str, Any]:
        """Take screenshot."""
        return self.get_dev_automation_client().screenshot(instance, port, wait_for, out)
    
    def dev_record(self, instance: Optional[str] = None, port: Optional[int] = None,
                   wait_for: Optional[str] = None, duration: int = 60000, out: Optional[str] = None) -> dict[str, Any]:
        """Record video."""
        return self.get_dev_automation_client().record(instance, port, wait_for, duration, out)
    
    def dev_cpu(self, instance: Optional[str] = None, port: Optional[int] = None,
                duration: int = 60000, interval: int = 5000, label: str = "run",
                compare: Optional[str] = None, out: Optional[str] = None) -> dict[str, Any]:
        """Profile CPU."""
        return self.get_dev_automation_client().cpu_profile(instance, port, duration, interval, label, compare, out)
    
    def dev_memory(self, instance: Optional[str] = None, port: Optional[int] = None,
                   label: str = "run", heap_snapshot: Optional[str] = None, out: Optional[str] = None) -> dict[str, Any]:
        """Profile memory."""
        return self.get_dev_automation_client().memory_profile(instance, port, label, heap_snapshot, out)


class OpenBotBackendSync:
    """Synchronous wrapper for OpenBotBackend."""
    
    def __init__(self, openbot_path: Optional[str] = None):
        self._backend = OpenBotBackend(openbot_path)
    
    def is_available(self) -> bool:
        return self._backend.is_available()
    
    # Server Mode
    def server_start(self, setup_page_port: Optional[int] = None) -> dict[str, Any]:
        return self._backend.server_start(setup_page_port)
    
    def server_stop(self) -> dict[str, Any]:
        return self._backend.server_stop()
    
    def server_status(self) -> dict[str, Any]:
        return self._backend.server_status()
    
    def server_login_start(self, email: str, name: Optional[str] = None) -> dict[str, Any]:
        return self._backend.server_login_start(email, name)
    
    def server_login_verify(self, challenge: str, code: str, name: Optional[str] = None) -> dict[str, Any]:
        return self._backend.server_login_verify(challenge, code, name)
    
    def server_login_claim(self, claim: str, name: Optional[str] = None) -> dict[str, Any]:
        return self._backend.server_login_claim(claim, name)
    
    def server_set_name(self, name: str) -> dict[str, Any]:
        return self._backend.server_set_name(name)
    
    def server_mobile_connect(self) -> dict[str, Any]:
        return self._backend.server_mobile_connect()
    
    def server_logout(self) -> dict[str, Any]:
        return self._backend.server_logout()
    
    # Dev Automation
    def dev_instances(self) -> dict[str, Any]:
        return self._backend.dev_instances()
    
    def dev_pages(self, instance: Optional[str] = None, port: Optional[int] = None) -> dict[str, Any]:
        return self._backend.dev_pages(instance, port)
    
    def dev_snapshot(self, instance: Optional[str] = None, port: Optional[int] = None, wait_for: Optional[str] = None) -> dict[str, Any]:
        return self._backend.dev_snapshot(instance, port, wait_for)
    
    def dev_click(self, role: str, name: str, instance: Optional[str] = None, port: Optional[int] = None,
                  wait_for: Optional[str] = None, exact: bool = False, allow_mutations: bool = False) -> dict[str, Any]:
        return self._backend.dev_click(role, name, instance, port, wait_for, exact, allow_mutations)
    
    def dev_type(self, role: str, name: str, text: str, instance: Optional[str] = None, port: Optional[int] = None,
                 wait_for: Optional[str] = None, exact: bool = False, submit: bool = False, allow_mutations: bool = False) -> dict[str, Any]:
        return self._backend.dev_type(role, name, text, instance, port, wait_for, exact, submit, allow_mutations)
    
    def dev_screenshot(self, instance: Optional[str] = None, port: Optional[int] = None, 
                       wait_for: Optional[str] = None, out: Optional[str] = None) -> dict[str, Any]:
        return self._backend.dev_screenshot(instance, port, wait_for, out)
    
    def dev_record(self, instance: Optional[str] = None, port: Optional[int] = None,
                   wait_for: Optional[str] = None, duration: int = 60000, out: Optional[str] = None) -> dict[str, Any]:
        return self._backend.dev_record(instance, port, wait_for, duration, out)
    
    def dev_cpu(self, instance: Optional[str] = None, port: Optional[int] = None,
                duration: int = 60000, interval: int = 5000, label: str = "run",
                compare: Optional[str] = None, out: Optional[str] = None) -> dict[str, Any]:
        return self._backend.dev_cpu(instance, port, duration, interval, label, compare, out)
    
    def dev_memory(self, instance: Optional[str] = None, port: Optional[int] = None,
                   label: str = "run", heap_snapshot: Optional[str] = None, out: Optional[str] = None) -> dict[str, Any]:
        return self._backend.dev_memory(instance, port, label, heap_snapshot, out)


def get_backend() -> OpenBotBackendSync:
    """Get backend instance with error handling."""
    try:
        return OpenBotBackendSync()
    except OpenBotNotFoundError as e:
        raise RuntimeError(str(e))