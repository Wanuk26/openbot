"""OpenBot session management for REPL."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .project import OpenBotProject, load_project, new_project, save_project


class SessionManager:
    """Manages the current OpenBot session state."""

    def __init__(self, session_dir: Path | None = None):
        self.session_dir = session_dir or Path.home() / ".cli-anything-openbot" / "sessions"
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.current: OpenBotProject | None = None
        self.current_path: Path | None = None

    def create(
        self,
        name: str,
        server_mode: bool = False,
        control_socket_path: str | None = None,
        setup_page_port: int | None = None,
    ) -> OpenBotProject:
        """Create a new session."""
        self.current = new_project(
            name=name,
            server_mode=server_mode,
            control_socket_path=control_socket_path,
            setup_page_port=setup_page_port,
        )
        self.current_path = self.session_dir / f"{name}.json"
        save_project(self.current, self.current_path)
        return self.current

    def open(self, path: Path) -> OpenBotProject:
        """Open an existing session."""
        self.current = load_project(path)
        self.current_path = path
        return self.current

    def save(self) -> None:
        """Save current session."""
        if self.current and self.current_path:
            save_project(self.current, self.current_path)

    def get_status(self) -> dict[str, Any]:
        """Get current session status."""
        if not self.current:
            return {"active": False}
        return {
            "active": True,
            "project_id": self.current.project_id,
            "name": self.current.name,
            "server_mode": self.current.server_mode,
            "account_status": self.current.account_status,
            "email": self.current.email,
            "server_name": self.current.server_name,
            "server_phase": self.current.server_phase,
            "modified": self.current.modified,
        }

    def update_account(self, status: str, email: str | None = None) -> None:
        """Update account status."""
        if self.current:
            self.current.account_status = status
            if email:
                self.current.email = email
            self.current.modified = True

    def update_server(self, name: str | None = None, phase: str | None = None) -> None:
        """Update server info."""
        if self.current:
            if name:
                self.current.server_name = name
            if phase:
                self.current.server_phase = phase
            self.current.modified = True

    def close(self) -> None:
        """Close current session."""
        if self.current:
            self.save()
        self.current = None
        self.current_path = None