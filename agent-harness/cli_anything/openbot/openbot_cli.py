#!/usr/bin/env python3
"""OpenBot CLI - Agent-native interface for OpenBot workspace."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import click
from prompt_toolkit import PromptSession
from prompt_toolkit.history import FileHistory
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory

from cli_anything.openbot.core.project import ProjectManager, AgentInfo
from cli_anything.openbot.utils.openbot_backend import (
    OpenBotBackendSync,
    OpenBotNotFoundError,
    ACPConnectionError,
)
from cli_anything.openbot.utils.repl_skin import ReplSkin


# Global state
project_manager: Optional[ProjectManager] = None
backend: Optional[OpenBotBackendSync] = None
skin = ReplSkin("openbot", version="1.0.0")


def get_project() -> ProjectManager:
    global project_manager
    if project_manager is None:
        project_manager = ProjectManager()
    return project_manager


def get_backend() -> OpenBotBackendSync:
    global backend
    if backend is None:
        backend = OpenBotBackendSync()
    return backend


def print_json(data: dict) -> None:
    """Print JSON output."""
    click.echo(json.dumps(data, indent=2, ensure_ascii=False))


def handle_error(ctx: click.Context, param: click.Parameter, value: bool) -> bool:
    """Handle --json flag globally."""
    return value


@click.group(
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.option(
    "--json", "json_output", is_flag=True, help="Output as JSON"
)
@click.option(
    "--session", "session_path", type=click.Path(), help="Session file path"
)
@click.option(
    "--workspace", "workspace_path", type=click.Path(), help="Workspace path"
)
@click.option(
    "--dry-run", is_flag=True, help="Run without saving changes"
)
@click.pass_context
def cli(ctx: click.Context, json_output: bool, session_path: Optional[str], workspace_path: Optional[str], dry_run: bool) -> None:
    """OpenBot CLI - Manage agents and workspaces from the command line.
    
    Run without a subcommand to enter interactive REPL mode.
    """
    ctx.ensure_object(dict)
    ctx.obj["json"] = json_output
    ctx.obj["session_path"] = session_path
    ctx.obj["workspace_path"] = workspace_path
    ctx.obj["dry_run"] = dry_run
    
    # Initialize project with session path
    global project_manager
    project_manager = ProjectManager(session_path) if session_path else ProjectManager()
    
    if ctx.invoked_subcommand is None:
        # Enter REPL mode
        run_repl(ctx.obj)


def run_repl(ctx_obj: dict) -> None:
    """Run interactive REPL session."""
    json_mode = ctx_obj.get("json", False)
    dry_run = ctx_obj.get("dry_run", False)
    
    if not json_mode:
        skin.print_banner()
        click.echo(f"Session: {project_manager.session_path}")
        click.echo(f"Active agent: {project_manager.state.active_agent_id or 'none'}")
        click.echo("Type 'help' for commands, 'exit' to quit.\n")
    
    history_file = Path.home() / ".openbot-cli-history"
    session = PromptSession(
        history=FileHistory(str(history_file)),
        auto_suggest=AutoSuggestFromHistory(),
    )
    
    while True:
        try:
            if json_mode:
                line = sys.stdin.readline()
                if not line:
                    break
                line = line.strip()
            else:
                project_name = project_manager.state.active_agent_id or "openbot"
                modified = "*" if project_manager.state.history and project_manager.state.history[-1].get("action") else ""
                prompt = skin.get_input(session, project_name=project_name, modified=bool(modified))
                line = prompt.strip()
            
            if not line:
                continue
            
            if line.lower() in ("exit", "quit", "q"):
                if not json_mode:
                    skin.print_goodbye()
                break
            
            if line.lower() in ("help", "h", "?"):
                if not json_mode:
                    skin.help(get_command_dict())
                continue
            
            # Parse and execute command
            execute_repl_command(line, json_mode, dry_run)
            
        except (EOFError, KeyboardInterrupt):
            if not json_mode:
                skin.print_goodbye()
            break
        except Exception as e:
            if json_mode:
                print_json({"error": str(e), "type": type(e).__name__})
            else:
                skin.error(f"Error: {e}")


def get_command_dict() -> dict:
    """Get command dictionary for REPL help."""
    return {
        "agent": ["create <name> <provider> [--model MODEL] [--instructions TEXT]", "list", "get <id>", "activate <id>", "remove <id>", "message <id> <text>"],
        "session": ["info", "save", "history"],
        "server": ["start [--port PORT]", "stop", "status"],
        "workspace": ["set <path>", "get"],
        "system": ["exit", "help"],
    }


def execute_repl_command(line: str, json_mode: bool, dry_run: bool) -> None:
    """Execute a REPL command line."""
    parts = line.split()
    if not parts:
        return
    
    cmd = parts[0].lower()
    args = parts[1:]
    
    try:
        if cmd == "agent":
            handle_agent_repl(args, json_mode, dry_run)
        elif cmd == "session":
            handle_session_repl(args, json_mode)
        elif cmd == "server":
            handle_server_repl(args, json_mode)
        elif cmd == "workspace":
            handle_workspace_repl(args, json_mode)
        elif cmd in ("exit", "quit", "q"):
            raise EOFError
        else:
            if json_mode:
                print_json({"error": f"Unknown command: {cmd}"})
            else:
                skin.error(f"Unknown command: {cmd}. Type 'help' for commands.")
    except Exception as e:
        if json_mode:
            print_json({"error": str(e), "type": type(e).__name__})
        else:
            skin.error(f"Error: {e}")


def handle_agent_repl(args: list, json_mode: bool, dry_run: bool) -> None:
    """Handle agent subcommands in REPL."""
    if not args:
        if json_mode:
            print_json({"error": "agent requires subcommand: create, list, get, activate, remove, message"})
        else:
            skin.error("Usage: agent <create|list|get|activate|remove|message>")
        return
    
    subcmd = args[0].lower()
    subargs = args[1:]
    
    if subcmd == "create":
        if len(subargs) < 2:
            if json_mode:
                print_json({"error": "agent create requires <name> <provider>"})
            else:
                skin.error("Usage: agent create <name> <provider> [--model MODEL] [--instructions TEXT]")
            return
        name, provider = subargs[0], subargs[1]
        model = None
        instructions = None
        for i, arg in enumerate(subargs[2:]):
            if arg == "--model" and i + 1 < len(subargs) - 2:
                model = subargs[i + 3]
            elif arg == "--instructions" and i + 1 < len(subargs) - 2:
                instructions = subargs[i + 3]
        
        try:
            agent = project_manager.create_agent(name, provider, model, instructions, auto_save=not dry_run)
            result = {"id": agent.id, "name": agent.name, "provider": agent.provider, "model": agent.model}
            if json_mode:
                print_json(result)
            else:
                skin.success(f"Created agent: {agent.name} ({agent.id}) [{provider}]")
        except Exception as e:
            if json_mode:
                print_json({"error": str(e)})
            else:
                skin.error(str(e))
    
    elif subcmd == "list":
        agents = project_manager.list_agents()
        result = [{"id": a.id, "name": a.name, "provider": a.provider, "model": a.model, "status": a.status} for a in agents]
        if json_mode:
            print_json({"agents": result})
        else:
            if agents:
                skin.table(["ID", "Name", "Provider", "Model", "Status"], 
                          [[a.id, a.name, a.provider, a.model or "-", a.status] for a in agents])
            else:
                skin.info("No agents created yet")
    
    elif subcmd == "get":
        if not subargs:
            if json_mode:
                print_json({"error": "agent get requires <id>"})
            else:
                skin.error("Usage: agent get <id>")
            return
        agent = project_manager.get_agent(subargs[0])
        if agent:
            result = {"id": agent.id, "name": agent.name, "provider": agent.provider, "model": agent.model, "instructions": agent.instructions, "workspace": agent.workspace_path, "status": agent.status}
            if json_mode:
                print_json(result)
            else:
                skin.table(["Property", "Value"], list(result.items()))
        else:
            if json_mode:
                print_json({"error": "Agent not found"})
            else:
                skin.error("Agent not found")
    
    elif subcmd == "activate":
        if not subargs:
            if json_mode:
                print_json({"error": "agent activate requires <id>"})
            else:
                skin.error("Usage: agent activate <id>")
            return
        if project_manager.set_active_agent(subargs[0]):
            if not dry_run:
                project_manager.save()
            if json_mode:
                print_json({"activated": subargs[0]})
            else:
                skin.success(f"Activated agent: {subargs[0]}")
        else:
            if json_mode:
                print_json({"error": "Agent not found"})
            else:
                skin.error("Agent not found")
    
    elif subcmd == "remove":
        if not subargs:
            if json_mode:
                print_json({"error": "agent remove requires <id>"})
            else:
                skin.error("Usage: agent remove <id>")
            return
        if project_manager.remove_agent(subargs[0]):
            if not dry_run:
                project_manager.save()
            if json_mode:
                print_json({"removed": subargs[0]})
            else:
                skin.success(f"Removed agent: {subargs[0]}")
        else:
            if json_mode:
                print_json({"error": "Agent not found"})
            else:
                skin.error("Agent not found")
    
    elif subcmd == "message":
        if len(subargs) < 2:
            if json_mode:
                print_json({"error": "agent message requires <id> <text>"})
            else:
                skin.error("Usage: agent message <id> <text>")
            return
        agent_id = subargs[0]
        message = " ".join(subargs[1:])
        
        # Try to send via ACP
        try:
            backend = get_backend()
            if not backend.is_available():
                if json_mode:
                    print_json({"error": "OpenBot not installed. Install from GitHub releases."})
                else:
                    skin.error("OpenBot not installed. Install from GitHub releases.")
                return
            
            result = backend.send_message(agent_id, message)
            if json_mode:
                print_json(result)
            else:
                skin.success("Message sent")
                if isinstance(result, dict) and "content" in result:
                    click.echo(result["content"])
        except Exception as e:
            if json_mode:
                print_json({"error": str(e)})
            else:
                skin.error(f"Failed to send message: {e}")
    
    else:
        if json_mode:
            print_json({"error": f"Unknown agent subcommand: {subcmd}"})
        else:
            skin.error(f"Unknown agent subcommand: {subcmd}")


def handle_session_repl(args: list, json_mode: bool) -> None:
    """Handle session subcommands in REPL."""
    if not args:
        if json_mode:
            print_json({"error": "session requires subcommand: info, save, history"})
        else:
            skin.error("Usage: session <info|save|history>")
        return
    
    subcmd = args[0].lower()
    
    if subcmd == "info":
        state = project_manager.state
        result = {
            "session_id": state.session_id,
            "created_at": state.created_at,
            "updated_at": state.updated_at,
            "active_agent": state.active_agent_id,
            "agent_count": len(state.agents),
            "history_count": len(state.history),
        }
        if json_mode:
            print_json(result)
        else:
            skin.table(["Property", "Value"], list(result.items()))
    
    elif subcmd == "save":
        project_manager.save()
        if json_mode:
            print_json({"saved": True, "path": str(project_manager.session_path)})
        else:
            skin.success(f"Session saved to {project_manager.session_path}")
    
    elif subcmd == "history":
        state = project_manager.state
        result = {"history": state.history}
        if json_mode:
            print_json(result)
        else:
            if state.history:
                for i, entry in enumerate(state.history):
                    click.echo(f"  {i+1}. [{entry['timestamp']}] {entry['action']}")
            else:
                skin.info("No history")
    
    else:
        if json_mode:
            print_json({"error": f"Unknown session subcommand: {subcmd}"})
        else:
            skin.error(f"Unknown session subcommand: {subcmd}")


def handle_server_repl(args: list, json_mode: bool) -> None:
    """Handle server subcommands in REPL."""
    if not args:
        if json_mode:
            print_json({"error": "server requires subcommand: start, stop, status"})
        else:
            skin.error("Usage: server <start|stop|status>")
        return
    
    subcmd = args[0].lower()
    
    try:
        backend = get_backend()
        if not backend.is_available():
            if json_mode:
                print_json({"error": "OpenBot not installed"})
            else:
                skin.error("OpenBot not installed")
            return
    except Exception as e:
        if json_mode:
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        return
    
    if subcmd == "start":
        port = None
        for i, arg in enumerate(args[1:]):
            if arg == "--port" and i + 1 < len(args) - 1:
                port = int(args[i + 2])
        result = backend.start_server(port=port)
        if json_mode:
            print_json(result)
        else:
            skin.success(f"Server started (PID: {result.get('pid')})")
    
    elif subcmd == "stop":
        result = backend.stop_server()
        if json_mode:
            print_json(result)
        else:
            skin.success("Server stopped")
    
    elif subcmd == "status":
        # Just check if backend is available
        result = {"available": True}
        if json_mode:
            print_json(result)
        else:
            skin.info("OpenBot backend available")
    
    else:
        if json_mode:
            print_json({"error": f"Unknown server subcommand: {subcmd}"})
        else:
            skin.error(f"Unknown server subcommand: {subcmd}")


def handle_workspace_repl(args: list, json_mode: bool) -> None:
    """Handle workspace subcommands in REPL."""
    if not args:
        if json_mode:
            print_json({"error": "workspace requires subcommand: set, get"})
        else:
            skin.error("Usage: workspace <set|get>")
        return
    
    subcmd = args[0].lower()
    
    if subcmd == "set":
        if len(args) < 2:
            if json_mode:
                print_json({"error": "workspace set requires <path>"})
            else:
                skin.error("Usage: workspace set <path>")
            return
        project_manager.state.workspace_path = args[1]
        project_manager.save()
        if json_mode:
            print_json({"workspace": args[1]})
        else:
            skin.success(f"Workspace set to: {args[1]}")
    
    elif subcmd == "get":
        ws = project_manager.state.workspace_path
        if json_mode:
            print_json({"workspace": ws})
        else:
            if ws:
                skin.info(f"Workspace: {ws}")
            else:
                skin.info("No workspace set")
    
    else:
        if json_mode:
            print_json({"error": f"Unknown workspace subcommand: {subcmd}"})
        else:
            skin.error(f"Unknown workspace subcommand: {subcmd}")


# Click subcommands for one-shot usage

@cli.group()
def agent() -> None:
    """Agent management commands."""
    pass


@agent.command()
@click.argument("name")
@click.argument("provider", type=click.Choice(["codex", "claude", "grok", "opencode", "cursor", "cline", "kimi", "devin", "copilot", "mistral", "hermes", "antigravity"]))
@click.option("--model", help="Model to use")
@click.option("--instructions", help="Agent instructions")
@click.option("--workspace", type=click.Path(), help="Workspace path")
@click.pass_context
def create(ctx: click.Context, name: str, provider: str, model: Optional[str], instructions: Optional[str], workspace: Optional[str]) -> None:
    """Create a new agent."""
    try:
        agent = project_manager.create_agent(name, provider, model, instructions, workspace, auto_save=not ctx.obj.get("dry_run"))
        result = {"id": agent.id, "name": agent.name, "provider": agent.provider, "model": agent.model}
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success(f"Created agent: {agent.name} ({agent.id}) [{provider}]")
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@agent.command()
@click.pass_context
def list(ctx: click.Context) -> None:
    """List all agents."""
    agents = project_manager.list_agents()
    result = [{"id": a.id, "name": a.name, "provider": a.provider, "model": a.model, "status": a.status} for a in agents]
    if ctx.obj.get("json"):
        print_json({"agents": result})
    else:
        if agents:
            skin.table(["ID", "Name", "Provider", "Model", "Status"], 
                      [[a.id, a.name, a.provider, a.model or "-", a.status] for a in agents])
        else:
            skin.info("No agents created yet")


@agent.command()
@click.argument("agent_id")
@click.pass_context
def get(ctx: click.Context, agent_id: str) -> None:
    """Get agent details."""
    agent = project_manager.get_agent(agent_id)
    if agent:
        result = {"id": agent.id, "name": agent.name, "provider": agent.provider, "model": agent.model, "instructions": agent.instructions, "workspace": agent.workspace_path, "status": agent.status}
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.table(["Property", "Value"], list(result.items()))
    else:
        if ctx.obj.get("json"):
            print_json({"error": "Agent not found"})
        else:
            skin.error("Agent not found")
        sys.exit(1)


@agent.command()
@click.argument("agent_id")
@click.pass_context
def activate(ctx: click.Context, agent_id: str) -> None:
    """Set active agent."""
    if project_manager.set_active_agent(agent_id):
        if not ctx.obj.get("dry_run"):
            project_manager.save()
        if ctx.obj.get("json"):
            print_json({"activated": agent_id})
        else:
            skin.success(f"Activated agent: {agent_id}")
    else:
        if ctx.obj.get("json"):
            print_json({"error": "Agent not found"})
        else:
            skin.error("Agent not found")
        sys.exit(1)


@agent.command()
@click.argument("agent_id")
@click.pass_context
def remove(ctx: click.Context, agent_id: str) -> None:
    """Remove an agent."""
    if project_manager.remove_agent(agent_id):
        if not ctx.obj.get("dry_run"):
            project_manager.save()
        if ctx.obj.get("json"):
            print_json({"removed": agent_id})
        else:
            skin.success(f"Removed agent: {agent_id}")
    else:
        if ctx.obj.get("json"):
            print_json({"error": "Agent not found"})
        else:
            skin.error("Agent not found")
        sys.exit(1)


@agent.command()
@click.argument("agent_id")
@click.argument("message")
@click.pass_context
def message(ctx: click.Context, agent_id: str, message: str) -> None:
    """Send message to agent via ACP."""
    try:
        backend = get_backend()
        if not backend.is_available():
            if ctx.obj.get("json"):
                print_json({"error": "OpenBot not installed"})
            else:
                skin.error("OpenBot not installed")
            sys.exit(1)
        
        result = backend.send_message(agent_id, message)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Message sent")
            if isinstance(result, dict) and "content" in result:
                click.echo(result["content"])
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(f"Failed: {e}")
        sys.exit(1)


@cli.group()
def session() -> None:
    """Session management commands."""
    pass


@session.command()
@click.pass_context
def info(ctx: click.Context) -> None:
    """Show session info."""
    state = project_manager.state
    result = {
        "session_id": state.session_id,
        "created_at": state.created_at,
        "updated_at": state.updated_at,
        "active_agent": state.active_agent_id,
        "agent_count": len(state.agents),
        "history_count": len(state.history),
    }
    if ctx.obj.get("json"):
        print_json(result)
    else:
        skin.table(["Property", "Value"], list(result.items()))


@session.command()
@click.pass_context
def save(ctx: click.Context) -> None:
    """Save session to file."""
    project_manager.save()
    if ctx.obj.get("json"):
        print_json({"saved": True, "path": str(project_manager.session_path)})
    else:
        skin.success(f"Session saved to {project_manager.session_path}")


@session.command()
@click.pass_context
def history(ctx: click.Context) -> None:
    """Show command history."""
    state = project_manager.state
    if ctx.obj.get("json"):
        print_json({"history": state.history})
    else:
        if state.history:
            for i, entry in enumerate(state.history):
                click.echo(f"  {i+1}. [{entry['timestamp']}] {entry['action']}")
        else:
            skin.info("No history")


@cli.group()
def server() -> None:
    """OpenBot server commands."""
    pass


@server.command()
@click.option("--port", type=int, help="Port to run server on")
@click.option("--workspace", type=click.Path(), help="Workspace path")
@click.pass_context
def start(ctx: click.Context, port: Optional[int], workspace: Optional[str]) -> None:
    """Start OpenBot server (headless)."""
    try:
        backend = get_backend()
        if not backend.is_available():
            if ctx.obj.get("json"):
                print_json({"error": "OpenBot not installed"})
            else:
                skin.error("OpenBot not installed")
            sys.exit(1)
        
        result = backend.start_server(workspace, port or 0)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success(f"Server started (PID: {result.get('pid')})")
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@server.command()
@click.pass_context
def stop(ctx: click.Context) -> None:
    """Stop OpenBot server."""
    try:
        backend = get_backend()
        result = backend.stop_server()
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Server stopped")
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@server.command()
@click.pass_context
def status(ctx: click.Context) -> None:
    """Check server status."""
    try:
        backend = get_backend()
        result = {"available": backend.is_available()}
        if ctx.obj.get("json"):
            print_json(result)
        else:
            if result["available"]:
                skin.info("OpenBot backend available")
            else:
                skin.warning("OpenBot not installed")
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@cli.group()
def workspace() -> None:
    """Workspace management commands."""
    pass


@workspace.command()
@click.argument("path", type=click.Path(exists=True))
@click.pass_context
def set(ctx: click.Context, path: str) -> None:
    """Set workspace path."""
    project_manager.state.workspace_path = path
    project_manager.save()
    if ctx.obj.get("json"):
        print_json({"workspace": path})
    else:
        skin.success(f"Workspace set to: {path}")


@workspace.command()
@click.pass_context
def get(ctx: click.Context) -> None:
    """Get current workspace path."""
    ws = project_manager.state.workspace_path
    if ctx.obj.get("json"):
        print_json({"workspace": ws})
    else:
        if ws:
            skin.info(f"Workspace: {ws}")
        else:
            skin.info("No workspace set")


@cli.command()
@click.pass_context
def repl(ctx: click.Context) -> None:
    """Enter interactive REPL mode."""
    run_repl(ctx.obj)


if __name__ == "__main__":
    cli()