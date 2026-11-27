"""OpenBot backend integration via ACP (Agent Client Protocol)."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional, AsyncGenerator

try:
    import websockets
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False


class OpenBotBackendError(Exception):
    """Base error for OpenBot backend."""
    pass


class OpenBotNotFoundError(OpenBotBackendError):
    """OpenBot executable not found."""
    pass


class ACPConnectionError(OpenBotBackendError):
    """Failed to connect via ACP."""
    pass


def find_openbot() -> str:
    """Find OpenBot executable."""
    # Check common locations
    candidates = [
        shutil.which("openbot"),
        os.path.expanduser("~/.local/bin/openbot"),
        "/usr/local/bin/openbot",
        "/opt/openbot/openbot",
    ]
    
    # Check AppImage
    home = Path.home()
    appimages = list(home.glob("OpenBot-*.AppImage"))
    if appimages:
        candidates.insert(0, str(appimages[0]))
    
    for candidate in candidates:
        if candidate and (Path(candidate).exists() if os.path.isabs(candidate) else shutil.which(candidate)):
            return candidate
    
    raise OpenBotNotFoundError(
        "OpenBot not found. Install from https://github.com/nightly-labs/openbot/releases\n"
        "Or run: curl -fsSL https://raw.githubusercontent.com/nightly-labs/openbot/main/scripts/install-server.sh | sudo bash"
    )


def find_openbot_cli() -> Optional[str]:
    """Find OpenBot CLI if available (server mode)."""
    # OpenBot server mode runs via `openbot` command with env vars
    try:
        return find_openbot()
    except OpenBotNotFoundError:
        return None


def verify_openbot_executable(path: str) -> bool:
    """Verify OpenBot executable exists and can run --version."""
    if not path:
        return False
    try:
        # Check file exists and is executable
        p = Path(path)
        if not p.exists() or not p.is_file():
            return False
        # Try to run --version (with timeout)
        result = subprocess.run(
            [path, "--version"],
            capture_output=True,
            timeout=5,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


class ACPClient:
    """ACP (Agent Client Protocol) client for communicating with OpenBot."""
    
    def __init__(self, endpoint: str = "stdio"):
        self.endpoint = endpoint
        self.process: Optional[subprocess.Popen] = None
        self.ws = None
        self._request_id = 0
        self._pending: dict[int, asyncio.Future] = {}
    
    async def connect_stdio(self, openbot_path: str, workspace: Optional[str] = None) -> None:
        """Connect via stdio (ACP over stdin/stdout)."""
        env = os.environ.copy()
        if workspace:
            env["OPENBOT_WORKSPACE"] = workspace
        env["OPENBOT_ACP"] = "1"  # Enable ACP mode
        
        self.process = subprocess.Popen(
            [openbot_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            text=True,
            bufsize=1,
        )
        
        # Start reader task
        asyncio.create_task(self._read_stdout())
    
    async def connect_ws(self, url: str) -> None:
        """Connect via WebSocket."""
        if not WEBSOCKETS_AVAILABLE:
            raise ACPConnectionError("websockets package not installed. pip install websockets")
        self.ws = await websockets.connect(url)
        asyncio.create_task(self._read_ws())
    
    async def _read_stdout(self) -> None:
        """Read responses from stdout."""
        if not self.process or not self.process.stdout:
            return
        loop = asyncio.get_event_loop()
        while True:
            line = await loop.run_in_executor(None, self.process.stdout.readline)
            if not line:
                break
            line = line.strip()
            if line:
                await self._handle_message(line)
    
    async def _read_ws(self) -> None:
        """Read responses from WebSocket."""
        if not self.ws:
            return
        async for message in self.ws:
            await self._handle_message(message)
    
    async def _handle_message(self, message: str) -> None:
        """Handle incoming ACP message."""
        try:
            data = json.loads(message)
            req_id = data.get("id")
            if req_id in self._pending:
                future = self._pending.pop(req_id)
                if "error" in data:
                    future.set_exception(Exception(data["error"]))
                else:
                    future.set_result(data.get("result"))
            # Handle notifications (no id)
        except json.JSONDecodeError:
            pass
    
    async def request(self, method: str, params: dict = None) -> Any:
        """Send ACP request and wait for response."""
        self._request_id += 1
        req_id = self._request_id
        future = asyncio.get_event_loop().create_future()
        self._pending[req_id] = future
        
        message = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params or {},
        }
        
        await self._send(json.dumps(message))
        
        try:
            return await asyncio.wait_for(future, timeout=30.0)
        except asyncio.TimeoutError:
            self._pending.pop(req_id, None)
            raise ACPConnectionError(f"Request {method} timed out")
    
    async def _send(self, message: str) -> None:
        """Send message via current transport."""
        if self.process and self.process.stdin:
            self.process.stdin.write(message + "\n")
            self.process.stdin.flush()
        elif self.ws:
            await self.ws.send(message)
        else:
            raise ACPConnectionError("Not connected")
    
    async def close(self) -> None:
        """Close connection."""
        if self.process:
            self.process.terminate()
            try:
                await asyncio.wait_for(asyncio.get_event_loop().run_in_executor(None, self.process.wait), timeout=5)
            except asyncio.TimeoutError:
                self.process.kill()
        if self.ws:
            await self.ws.close()


class OpenBotBackend:
    """High-level OpenBot backend for CLI operations."""
    
    def __init__(self, session_path: Optional[str] = None, openbot_path: Optional[str] = None):
        self.session_path = session_path
        self.openbot_path = openbot_path or find_openbot_cli()
        self._acp: Optional[ACPClient] = None
        self._server_process: Optional[subprocess.Popen] = None
    
    def is_available(self) -> bool:
        """Check if OpenBot is available and executable."""
        return self.openbot_path is not None and verify_openbot_executable(self.openbot_path)
    
    def start_server(self, workspace: Optional[str] = None, port: int = 0) -> dict[str, Any]:
        """Start OpenBot in server mode (headless)."""
        if not self.openbot_path:
            raise OpenBotNotFoundError("OpenBot not found")
        
        env = os.environ.copy()
        env["OPENBOT_SERVER"] = "1"
        env["OPENBOT_HOSTED_SERVER"] = "1"
        if workspace:
            env["OPENBOT_WORKSPACE"] = workspace
        if port:
            env["OPENBOT_PORT"] = str(port)
        
        self._server_process = subprocess.Popen(
            [self.openbot_path],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        
        # Wait for server to start
        time.sleep(3)
        
        # Check if process is still alive
        if self._server_process.poll() is not None:
            stdout, stderr = self._server_process.communicate()
            raise OpenBotBackendError(f"OpenBot server failed to start: {stderr.decode()}")
        
        return {
            "status": "started",
            "pid": self._server_process.pid,
            "workspace": workspace,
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
    
    async def connect_acp(self, workspace: Optional[str] = None) -> ACPClient:
        """Connect to OpenBot via ACP."""
        if not self.openbot_path:
            raise OpenBotNotFoundError("OpenBot not found")
        
        self._acp = ACPClient()
        await self._acp.connect_stdio(self.openbot_path, workspace)
        return self._acp
    
    async def create_agent(
        self,
        name: str,
        provider: str,
        model: Optional[str] = None,
        instructions: Optional[str] = None,
        workspace: Optional[str] = None,
    ) -> dict[str, Any]:
        """Create an agent via ACP."""
        if not self._acp:
            await self.connect_acp(workspace)
        
        params = {
            "name": name,
            "provider": provider,
        }
        if model:
            params["model"] = model
        if instructions:
            params["instructions"] = instructions
        
        return await self._acp.request("agent/create", params)
    
    async def send_message(
        self,
        agent_id: str,
        message: str,
        workspace: Optional[str] = None,
    ) -> dict[str, Any]:
        """Send message to agent via ACP."""
        if not self._acp:
            await self.connect_acp(workspace)
        
        return await self._acp.request("agent/message", {
            "agentId": agent_id,
            "message": message,
        })
    
    async def list_agents(self, workspace: Optional[str] = None) -> dict[str, Any]:
        """List agents via ACP."""
        if not self._acp:
            await self.connect_acp(workspace)
        
        return await self._acp.request("agent/list", {})
    
    async def get_agent(self, agent_id: str, workspace: Optional[str] = None) -> dict[str, Any]:
        """Get agent info via ACP."""
        if not self._acp:
            await self.connect_acp(workspace)
        
        return await self._acp.request("agent/get", {"agentId": agent_id})
    
    async def close(self) -> None:
        """Close all connections."""
        if self._acp:
            await self._acp.close()
            self._acp = None
        self.stop_server()


# Sync wrapper for CLI commands
class OpenBotBackendSync:
    """Synchronous wrapper for OpenBotBackend."""
    
    def __init__(self, session_path: Optional[str] = None, openbot_path: Optional[str] = None):
        self._backend = OpenBotBackend(session_path, openbot_path)
    
    def is_available(self) -> bool:
        return self._backend.is_available()
    
    def start_server(self, workspace: Optional[str] = None, port: int = 0) -> dict[str, Any]:
        return self._backend.start_server(workspace, port)
    
    def stop_server(self) -> dict[str, Any]:
        return self._backend.stop_server()
    
    def create_agent(
        self,
        name: str,
        provider: str,
        model: Optional[str] = None,
        instructions: Optional[str] = None,
        workspace: Optional[str] = None,
    ) -> dict[str, Any]:
        return asyncio.run(self._backend.create_agent(name, provider, model, instructions, workspace))
    
    def send_message(
        self,
        agent_id: str,
        message: str,
        workspace: Optional[str] = None,
    ) -> dict[str, Any]:
        return asyncio.run(self._backend.send_message(agent_id, message, workspace))
    
    def list_agents(self, workspace: Optional[str] = None) -> dict[str, Any]:
        return asyncio.run(self._backend.list_agents(workspace))
    
    def get_agent(self, agent_id: str, workspace: Optional[str] = None) -> dict[str, Any]:
        return asyncio.run(self._backend.get_agent(agent_id, workspace))
    
    def close(self) -> None:
        asyncio.run(self._backend.close())


def get_backend() -> OpenBotBackendSync:
    """Get backend instance with error handling."""
    try:
        return OpenBotBackendSync()
    except OpenBotNotFoundError as e:
        raise RuntimeError(str(e))