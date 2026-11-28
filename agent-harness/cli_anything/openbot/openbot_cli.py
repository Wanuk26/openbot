#!/usr/bin/env python3
"""OpenBot CLI - Agent-native interface for OpenBot workspace (real architecture).

OpenBot provides:
1. Server Mode (OPENBOT_SERVER=1) — Unix socket HTTP API for hosted server setup
2. Dev Automation (scripts/dev-automation/cli.ts) — CDP-based browser automation

This CLI does NOT provide ACP agent management (OpenBot is an ACP client, not server).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import click
from prompt_toolkit import PromptSession
from prompt_toolkit.history import FileHistory
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory

from cli_anything.openbot.utils.openbot_backend import (
    OpenBotBackendSync,
    OpenBotNotFoundError,
    ServerModeError,
    DevAutomationError,
)
from cli_anything.openbot.utils.repl_skin import ReplSkin


# Global state
backend: Optional[OpenBotBackendSync] = None
skin = ReplSkin("openbot", version="1.0.0")


def get_backend() -> OpenBotBackendSync:
    global backend
    if backend is None:
        backend = OpenBotBackendSync()
    return backend


def print_json(data: dict) -> None:
    """Print JSON output."""
    click.echo(json.dumps(data, indent=2, ensure_ascii=False))


@click.group(
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.option(
    "--json", "json_output", is_flag=True, help="Output as JSON"
)
@click.option(
    "--session", "session_path", type=click.Path(), help="Session file path (unused - kept for compatibility)"
)
@click.option(
    "--workspace", "workspace_path", type=click.Path(), help="Workspace path (unused - kept for compatibility)"
)
@click.option(
    "--dry-run", is_flag=True, help="Run without saving changes (no-op for this architecture)"
)
@click.pass_context
def cli(ctx: click.Context, json_output: bool, session_path: Optional[str], workspace_path: Optional[str], dry_run: bool) -> None:
    """OpenBot CLI - Server Mode & Dev Automation for AI Agents.

    Run without a subcommand to enter interactive REPL mode.

    Note: OpenBot is an ACP CLIENT (connects to Codex, Claude, etc.), not an ACP server.
    This CLI controls OpenBot's Server Mode (Unix socket HTTP) and Dev Automation (CDP).
    """
    ctx.ensure_object(dict)
    ctx.obj["json"] = json_output
    ctx.obj["session_path"] = session_path
    ctx.obj["workspace_path"] = workspace_path
    ctx.obj["dry_run"] = dry_run

    if ctx.invoked_subcommand is None:
        run_repl(ctx.obj)


def run_repl(ctx_obj: dict) -> None:
    """Run interactive REPL session."""
    json_mode = ctx_obj.get("json", False)
    dry_run = ctx_obj.get("dry_run", False)

    if not json_mode:
        skin.print_banner()
        click.echo("OpenBot CLI - Server Mode & Dev Automation")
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
                prompt = skin.get_input(session, project_name="openbot", modified=False)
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
        "server": ["start [--port PORT]", "stop", "status", "login-start <email> [--name NAME]", "login-verify <challenge> <code> [--name NAME]", "login-claim <claim> [--name NAME]", "set-name <name>", "mobile-connect", "logout"],
        "dev": ["instances", "pages [--instance ID] [--port PORT]", "snapshot [--instance ID] [--port PORT] [--wait-for ROLE,NAME]", "click --role ROLE --name NAME [--instance ID] [--port PORT] [--wait-for ROLE,NAME] [--exact] [--allow-mutations]", "type --role ROLE --name NAME --text TEXT [--instance ID] [--port PORT] [--wait-for ROLE,NAME] [--exact] [--submit] [--allow-mutations]", "screenshot [--instance ID] [--port PORT] [--wait-for ROLE,NAME] [--out PATH]", "record [--instance ID] [--port PORT] [--wait-for ROLE,NAME] [--duration MS] [--out PATH]", "cpu [--instance ID] [--port PORT] [--duration MS] [--interval MS] [--label LABEL] [--compare PATH] [--out PATH]", "memory [--instance ID] [--port PORT] [--label LABEL] [--heap-snapshot TARGET] [--out PATH]"],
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
        if cmd == "server":
            handle_server_repl(args, json_mode)
        elif cmd == "dev":
            handle_dev_repl(args, json_mode)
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


def handle_server_repl(args: list, json_mode: bool) -> None:
    """Handle server subcommands in REPL."""
    if not args:
        if json_mode:
            print_json({"error": "server requires subcommand: start, stop, status, login-start, login-verify, login-claim, set-name, mobile-connect, logout"})
        else:
            skin.error("Usage: server <start|stop|status|login-start|login-verify|login-claim|set-name|mobile-connect|logout>")
        return

    subcmd = args[0].lower()
    subargs = args[1:]

    try:
        backend = get_backend()

        if subcmd == "start":
            port = None
            for i, arg in enumerate(subargs):
                if arg == "--port" and i + 1 < len(subargs):
                    port = int(subargs[i + 1])
            result = backend.server_start(port)
            if json_mode:
                print_json(result)
            else:
                skin.success(f"Server started (PID: {result.get('pid')})")

        elif subcmd == "stop":
            result = backend.server_stop()
            if json_mode:
                print_json(result)
            else:
                skin.success("Server stopped")

        elif subcmd == "status":
            result = backend.server_status()
            if json_mode:
                print_json(result)
            else:
                skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "login-start":
            if not subargs:
                if json_mode:
                    print_json({"error": "login-start requires <email>"})
                else:
                    skin.error("Usage: server login-start <email> [--name NAME]")
                return
            email = subargs[0]
            name = None
            for i, arg in enumerate(subargs[1:]):
                if arg == "--name" and i + 1 < len(subargs) - 1:
                    name = subargs[i + 2]
            result = backend.server_login_start(email, name)
            if json_mode:
                print_json(result)
            else:
                skin.success("Login started")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "login-verify":
            if len(subargs) < 2:
                if json_mode:
                    print_json({"error": "login-verify requires <challenge> <code>"})
                else:
                    skin.error("Usage: server login-verify <challenge> <code> [--name NAME]")
                return
            challenge, code = subargs[0], subargs[1]
            name = None
            for i, arg in enumerate(subargs[2:]):
                if arg == "--name" and i + 1 < len(subargs) - 2:
                    name = subargs[i + 3]
            result = backend.server_login_verify(challenge, code, name)
            if json_mode:
                print_json(result)
            else:
                skin.success("Login verified")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "login-claim":
            if not subargs:
                if json_mode:
                    print_json({"error": "login-claim requires <claim>"})
                else:
                    skin.error("Usage: server login-claim <claim> [--name NAME]")
                return
            claim = subargs[0]
            name = None
            for i, arg in enumerate(subargs[1:]):
                if arg == "--name" and i + 1 < len(subargs) - 1:
                    name = subargs[i + 2]
            result = backend.server_login_claim(claim, name)
            if json_mode:
                print_json(result)
            else:
                skin.success("Login claimed")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "set-name":
            if not subargs:
                if json_mode:
                    print_json({"error": "set-name requires <name>"})
                else:
                    skin.error("Usage: server set-name <name>")
                return
            result = backend.server_set_name(subargs[0])
            if json_mode:
                print_json(result)
            else:
                skin.success("Name set")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "mobile-connect":
            result = backend.server_mobile_connect()
            if json_mode:
                print_json(result)
            else:
                skin.success("Mobile connect created")
                if result and "qr" in result:
                    skin.info("QR code generated (base64)")

        elif subcmd == "logout":
            result = backend.server_logout()
            if json_mode:
                print_json(result)
            else:
                skin.success("Logged out")

        else:
            if json_mode:
                print_json({"error": f"Unknown server subcommand: {subcmd}"})
            else:
                skin.error(f"Unknown server subcommand: {subcmd}")

    except Exception as e:
        if json_mode:
            print_json({"error": str(e), "type": type(e).__name__})
        else:
            skin.error(f"Error: {e}")


def handle_dev_repl(args: list, json_mode: bool) -> None:
    """Handle dev automation subcommands in REPL."""
    if not args:
        if json_mode:
            print_json({"error": "dev requires subcommand: instances, pages, snapshot, click, type, screenshot, record, cpu, memory"})
        else:
            skin.error("Usage: dev <instances|pages|snapshot|click|type|screenshot|record|cpu|memory>")
        return

    subcmd = args[0].lower()
    subargs = args[1:]

    try:
        backend = get_backend()

        # Parse common args
        instance = None
        port = None
        wait_for = None
        exact = False
        allow_mutations = False
        for i, arg in enumerate(subargs):
            if arg == "--instance" and i + 1 < len(subargs):
                instance = subargs[i + 1]
            elif arg == "--port" and i + 1 < len(subargs):
                port = int(subargs[i + 1])
            elif arg == "--wait-for" and i + 1 < len(subargs):
                wait_for = subargs[i + 1]
            elif arg == "--exact":
                exact = True
            elif arg == "--allow-mutations":
                allow_mutations = True

        if subcmd == "instances":
            result = backend.dev_instances()
            if json_mode:
                print_json(result)
            else:
                data = result.get("instances", [])
                if data:
                    skin.table(["ID", "Service", "Port", "PID", "Project"],
                              [[d.get("instanceId", ""), d.get("service", ""), str(d.get("remoteDebuggingPort", "")), str(d.get("pid", "")), d.get("projectRoot", "")] for d in data])
                else:
                    skin.info("No dev instances running")

        elif subcmd == "pages":
            result = backend.dev_pages(instance, port)
            if json_mode:
                print_json(result)
            else:
                data = result.get("pages", [])
                if data:
                    skin.table(["ID", "URL", "Title"],
                              [[d.get("id", ""), d.get("url", ""), d.get("title", "")] for d in data])
                else:
                    skin.info("No pages found")

        elif subcmd == "snapshot":
            result = backend.dev_snapshot(instance, port, wait_for)
            if json_mode:
                print_json(result)
            else:
                skin.success("Snapshot taken")
                skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "click":
            if len(subargs) < 4 or subargs[0] != "--role" or subargs[2] != "--name":
                if json_mode:
                    print_json({"error": "click requires --role ROLE --name NAME"})
                else:
                    skin.error("Usage: dev click --role ROLE --name NAME [--instance ID] [--port PORT] [--wait-for ROLE,NAME] [--exact] [--allow-mutations]")
                return
            role = subargs[1]
            name = subargs[3]
            result = backend.dev_click(role, name, instance, port, wait_for, exact, allow_mutations)
            if json_mode:
                print_json(result)
            else:
                skin.success(f"Clicked {role} '{name}'")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "type":
            if len(subargs) < 6 or subargs[0] != "--role" or subargs[2] != "--name" or subargs[4] != "--text":
                if json_mode:
                    print_json({"error": "type requires --role ROLE --name NAME --text TEXT"})
                else:
                    skin.error("Usage: dev type --role ROLE --name NAME --text TEXT [--instance ID] [--port PORT] [--wait-for ROLE,NAME] [--exact] [--submit] [--allow-mutations]")
                return
            role = subargs[1]
            name = subargs[3]
            text = subargs[5]
            submit = False
            for i, arg in enumerate(subargs):
                if arg == "--submit":
                    submit = True
            result = backend.dev_type(role, name, text, instance, port, wait_for, exact, submit, allow_mutations)
            if json_mode:
                print_json(result)
            else:
                skin.success(f"Typed in {role} '{name}'")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "screenshot":
            out = None
            for i, arg in enumerate(subargs):
                if arg == "--out" and i + 1 < len(subargs):
                    out = subargs[i + 1]
            result = backend.dev_screenshot(instance, port, wait_for, out)
            if json_mode:
                print_json(result)
            else:
                skin.success("Screenshot taken")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "record":
            duration = 60000
            out = None
            for i, arg in enumerate(subargs):
                if arg == "--duration" and i + 1 < len(subargs):
                    duration = int(subargs[i + 1])
                elif arg == "--out" and i + 1 < len(subargs):
                    out = subargs[i + 1]
            result = backend.dev_record(instance, port, wait_for, duration, out)
            if json_mode:
                print_json(result)
            else:
                skin.success("Recording completed")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "cpu":
            duration = 60000
            interval = 5000
            label = "run"
            compare = None
            out = None
            for i, arg in enumerate(subargs):
                if arg == "--duration" and i + 1 < len(subargs):
                    duration = int(subargs[i + 1])
                elif arg == "--interval" and i + 1 < len(subargs):
                    interval = int(subargs[i + 1])
                elif arg == "--label" and i + 1 < len(subargs):
                    label = subargs[i + 1]
                elif arg == "--compare" and i + 1 < len(subargs):
                    compare = subargs[i + 1]
                elif arg == "--out" and i + 1 < len(subargs):
                    out = subargs[i + 1]
            result = backend.dev_cpu(instance, port, duration, interval, label, compare, out)
            if json_mode:
                print_json(result)
            else:
                skin.success("CPU profiling completed")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        elif subcmd == "memory":
            label = "run"
            heap_snapshot = None
            out = None
            for i, arg in enumerate(subargs):
                if arg == "--label" and i + 1 < len(subargs):
                    label = subargs[i + 1]
                elif arg == "--heap-snapshot" and i + 1 < len(subargs):
                    heap_snapshot = subargs[i + 1]
                elif arg == "--out" and i + 1 < len(subargs):
                    out = subargs[i + 1]
            result = backend.dev_memory(instance, port, label, heap_snapshot, out)
            if json_mode:
                print_json(result)
            else:
                skin.success("Memory profiling completed")
                if result:
                    skin.table(["Key", "Value"], list(result.items()))

        else:
            if json_mode:
                print_json({"error": f"Unknown dev subcommand: {subcmd}"})
            else:
                skin.error(f"Unknown dev subcommand: {subcmd}")

    except Exception as e:
        if json_mode:
            print_json({"error": str(e), "type": type(e).__name__})
        else:
            skin.error(f"Error: {e}")


# Click subcommands for one-shot usage

@click.group()
def server() -> None:
    """OpenBot Server Mode (Unix socket HTTP API) commands."""
    pass


@server.command()
@click.option("--port", type=int, help="Setup page port")
@click.pass_context
def server_start(ctx: click.Context, port: Optional[int]) -> None:
    """Start OpenBot Server Mode (headless)."""
    try:
        backend = get_backend()
        result = backend.server_start(port)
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
def server_stop(ctx: click.Context) -> None:
    """Stop OpenBot Server Mode."""
    try:
        backend = get_backend()
        result = backend.server_stop()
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
def server_status(ctx: click.Context) -> None:
    """Check Server Mode status."""
    try:
        backend = get_backend()
        result = backend.server_status()
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@server.command()
@click.argument("email")
@click.option("--name", help="Server name")
@click.pass_context
def server_login_start(ctx: click.Context, email: str, name: Optional[str]) -> None:
    """Start login flow."""
    try:
        backend = get_backend()
        result = backend.server_login_start(email, name)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Login started")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@server.command()
@click.argument("challenge")
@click.argument("code")
@click.option("--name", help="Server name")
@click.pass_context
def server_login_verify(ctx: click.Context, challenge: str, code: str, name: Optional[str]) -> None:
    """Verify login code."""
    try:
        backend = get_backend()
        result = backend.server_login_verify(challenge, code, name)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Login verified")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@server.command()
@click.argument("claim")
@click.option("--name", help="Server name")
@click.pass_context
def server_login_claim(ctx: click.Context, claim: str, name: Optional[str]) -> None:
    """Claim login with server claim."""
    try:
        backend = get_backend()
        result = backend.server_login_claim(claim, name)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Login claimed")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@server.command()
@click.argument("name")
@click.pass_context
def server_set_name(ctx: click.Context, name: str) -> None:
    """Set server name."""
    try:
        backend = get_backend()
        result = backend.server_set_name(name)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Name set")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@server.command()
@click.pass_context
def server_mobile_connect(ctx: click.Context) -> None:
    """Create mobile connect QR."""
    try:
        backend = get_backend()
        result = backend.server_mobile_connect()
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Mobile connect created")
            if result and "qr" in result:
                skin.info("QR code generated (base64)")
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@server.command()
@click.pass_context
def server_logout(ctx: click.Context) -> None:
    """Logout."""
    try:
        backend = get_backend()
        result = backend.server_logout()
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Logged out")
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@click.group()
def dev() -> None:
    """OpenBot Dev Automation (CDP-based browser automation) commands."""
    pass


@dev.command()
@click.pass_context
def dev_instances(ctx: click.Context) -> None:
    """List dev instances."""
    try:
        backend = get_backend()
        result = backend.dev_instances()
        if ctx.obj.get("json"):
            print_json(result)
        else:
            data = result.get("instances", [])
            if data:
                skin.table(["ID", "Service", "Port", "PID", "Project"],
                          [[d.get("instanceId", ""), d.get("service", ""), str(d.get("remoteDebuggingPort", "")), str(d.get("pid", "")), d.get("projectRoot", "")] for d in data])
            else:
                skin.info("No dev instances running")
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@dev.command()
@click.option("--instance", help="Instance ID")
@click.option("--port", type=int, help="Remote debugging port")
@click.pass_context
def dev_pages(ctx: click.Context, instance: Optional[str], port: Optional[int]) -> None:
    """List pages in instance."""
    try:
        backend = get_backend()
        result = backend.dev_pages(instance, port)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            data = result.get("pages", [])
            if data:
                skin.table(["ID", "URL", "Title"],
                          [[d.get("id", ""), d.get("url", ""), d.get("title", "")] for d in data])
            else:
                skin.info("No pages found")
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@dev.command()
@click.option("--instance", help="Instance ID")
@click.option("--port", type=int, help="Remote debugging port")
@click.option("--wait-for", help="Wait for role,name before snapshot")
@click.pass_context
def dev_snapshot(ctx: click.Context, instance: Optional[str], port: Optional[int], wait_for: Optional[str]) -> None:
    """Take page snapshot."""
    try:
        backend = get_backend()
        result = backend.dev_snapshot(instance, port, wait_for)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Snapshot taken")
            skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@dev.command()
@click.option("--role", required=True, help="ARIA role")
@click.option("--name", required=True, help="Element name")
@click.option("--instance", help="Instance ID")
@click.option("--port", type=int, help="Remote debugging port")
@click.option("--wait-for", help="Wait for role,name before click")
@click.option("--exact", is_flag=True, help="Exact name match")
@click.option("--allow-mutations", is_flag=True, help="Allow mutations on non-named instance")
@click.pass_context
def dev_click(ctx: click.Context, role: str, name: str, instance: Optional[str], port: Optional[int], wait_for: Optional[str], exact: bool, allow_mutations: bool) -> None:
    """Click element by role."""
    try:
        backend = get_backend()
        result = backend.dev_click(role, name, instance, port, wait_for, exact, allow_mutations)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success(f"Clicked {role} '{name}'")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@dev.command()
@click.option("--role", required=True, help="ARIA role")
@click.option("--name", required=True, help="Element name")
@click.option("--text", required=True, help="Text to type")
@click.option("--instance", help="Instance ID")
@click.option("--port", type=int, help="Remote debugging port")
@click.option("--wait-for", help="Wait for role,name before typing")
@click.option("--exact", is_flag=True, help="Exact name match")
@click.option("--submit", is_flag=True, help="Submit after typing (Enter)")
@click.option("--allow-mutations", is_flag=True, help="Allow mutations on non-named instance")
@click.pass_context
def dev_type(ctx: click.Context, role: str, name: str, text: str, instance: Optional[str], port: Optional[int], wait_for: Optional[str], exact: bool, submit: bool, allow_mutations: bool) -> None:
    """Type text into element."""
    try:
        backend = get_backend()
        result = backend.dev_type(role, name, text, instance, port, wait_for, exact, submit, allow_mutations)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success(f"Typed in {role} '{name}'")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@dev.command()
@click.option("--instance", help="Instance ID")
@click.option("--port", type=int, help="Remote debugging port")
@click.option("--wait-for", help="Wait for role,name before screenshot")
@click.option("--out", help="Output file path")
@click.pass_context
def dev_screenshot(ctx: click.Context, instance: Optional[str], port: Optional[int], wait_for: Optional[str], out: Optional[str]) -> None:
    """Take screenshot."""
    try:
        backend = get_backend()
        result = backend.dev_screenshot(instance, port, wait_for, out)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Screenshot taken")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@dev.command()
@click.option("--instance", help="Instance ID")
@click.option("--port", type=int, help="Remote debugging port")
@click.option("--wait-for", help="Wait for role,name before recording")
@click.option("--duration", type=int, default=60000, help="Duration in ms")
@click.option("--out", help="Output file path")
@click.pass_context
def dev_record(ctx: click.Context, instance: Optional[str], port: Optional[int], wait_for: Optional[str], duration: int, out: Optional[str]) -> None:
    """Record video."""
    try:
        backend = get_backend()
        result = backend.dev_record(instance, port, wait_for, duration, out)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Recording completed")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@dev.command()
@click.option("--instance", help="Instance ID")
@click.option("--port", type=int, help="Remote debugging port")
@click.option("--duration", type=int, default=60000, help="Duration in ms")
@click.option("--interval", type=int, default=5000, help="Sampling interval in ms")
@click.option("--label", default="run", help="Profile label")
@click.option("--compare", help="Path to baseline report for comparison")
@click.option("--out", help="Output file path")
@click.pass_context
def dev_cpu(ctx: click.Context, instance: Optional[str], port: Optional[int], duration: int, interval: int, label: str, compare: Optional[str], out: Optional[str]) -> None:
    """Profile CPU."""
    try:
        backend = get_backend()
        result = backend.dev_cpu(instance, port, duration, interval, label, compare, out)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("CPU profiling completed")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@dev.command()
@click.option("--instance", help="Instance ID")
@click.option("--port", type=int, help="Remote debugging port")
@click.option("--label", default="run", help="Profile label")
@click.option("--heap-snapshot", help="Target for heap snapshot (role,name)")
@click.option("--out", help="Output file path")
@click.pass_context
def dev_memory(ctx: click.Context, instance: Optional[str], port: Optional[int], label: str, heap_snapshot: Optional[str], out: Optional[str]) -> None:
    """Profile memory."""
    try:
        backend = get_backend()
        result = backend.dev_memory(instance, port, label, heap_snapshot, out)
        if ctx.obj.get("json"):
            print_json(result)
        else:
            skin.success("Memory profiling completed")
            if result:
                skin.table(["Key", "Value"], list(result.items()))
    except Exception as e:
        if ctx.obj.get("json"):
            print_json({"error": str(e)})
        else:
            skin.error(str(e))
        sys.exit(1)


@cli.command()
@click.pass_context
def repl(ctx: click.Context) -> None:
    """Enter interactive REPL mode."""
    run_repl(ctx.obj)


# Register subcommand groups
cli.add_command(server)
cli.add_command(dev)


if __name__ == "__main__":
    cli()