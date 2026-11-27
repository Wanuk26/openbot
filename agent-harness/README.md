# cli-anything-openbot

Agent-native CLI for [OpenBot](https://github.com/nightly-labs/openbot) — a local-first multi-agent desktop workspace for Codex, Claude, Grok, and other AI agents.

## Requirements

- **Linux x86_64** (required for OpenBot AppImage/server mode)
- **FUSE** (`/dev/fuse` must be available)
- **Python 3.10+**
- **sudo** access (for OpenBot installation)

## Quick Start (Linux x86_64)

```bash
# 1. Clone and enter the harness
cd openbot/agent-harness

# 2. Run automated setup & verification (installs OpenBot, installs CLI, runs all tests)
bash scripts/setup_and_verify_linux.sh
```

This script will:
- Verify x86_64 architecture and FUSE availability
- Install OpenBot via official script (if not present)
- Install `cli-anything-openbot` in editable mode
- Run full test suite (unit + subprocess + conditional E2E)
- Execute smoke test with real OpenBot backend

## Manual Installation

If you prefer manual steps:

```bash
# 1. Install OpenBot (requires sudo, FUSE, x86_64)
curl -fsSL https://raw.githubusercontent.com/nightly-labs/openbot/main/scripts/install-server.sh | sudo bash

# 2. Verify OpenBot
openbot --version

# 3. Install cli-anything-openbot
cd agent-harness
pip install -e .
# Or with WebSocket ACP support:
pip install -e .[acp]
```

## Usage

### REPL Mode (Interactive)

```bash
cli-anything-openbot
```

```
╔══════════════════════════════════════════╗
║       cli-anything-openbot v1.0.0       ║
║     OpenBot CLI for AI Agents           ║
╚══════════════════════════════════════════╝

Session: /home/user/.openbot-cli.json
Active agent: none
Type 'help' for commands, 'exit' to quit.

openbot> agent create my-codex codex --model gpt-4
✓ Created agent: my-codex (a1b2c3d4) [codex]

openbot> agent list
┌──────────┬──────────┬──────────┬───────┬────────┐
│ ID       │ Name     │ Provider │ Model │ Status │
├──────────┼──────────┼──────────┼───────┼────────┤
│ a1b2c3d4 │ my-codex │ codex    │ gpt-4 │ idle   │
└──────────┴──────────┴──────────┴───────┴────────┘

openbot> agent message a1b2c3d4 "Create a Python script that prints hello world"
✓ Message sent
```

### One-Shot Commands

```bash
# Create agent
cli-anything-openbot --json agent create my-claude claude --model sonnet

# List agents
cli-anything-openbot --json agent list

# Send message to agent
cli-anything-openbot --json agent message a1b2c3d4 "Analyze this codebase"

# Start OpenBot server (headless)
cli-anything-openbot server start --port 8080

# Session management
cli-anything-openbot --json session info
cli-anything-openbot --json workspace set /path/to/workspace
```

### JSON Output (for AI agents)

All commands support `--json` flag for structured output:

```bash
$ cli-anything-openbot --json agent list
{
  "agents": [
    {
      "id": "a1b2c3d4",
      "name": "my-codex",
      "provider": "codex",
      "model": "gpt-4",
      "status": "idle"
    }
  ]
}
```

## Commands

### Agent Management

| Command | Description |
|---------|-------------|
| `agent create <name> <provider>` | Create new agent |
| `agent list` | List all agents |
| `agent get <id>` | Get agent details |
| `agent activate <id>` | Set active agent |
| `agent remove <id>` | Remove agent |
| `agent message <id> <text>` | Send message via ACP |

Providers: `codex`, `claude`, `grok`, `opencode`, `cursor`, `cline`, `kimi`, `devin`, `copilot`, `mistral`, `hermes`, `antigravity`

### Session Management

| Command | Description |
|---------|-------------|
| `session info` | Show session info |
| `session save` | Save session to file |
| `session history` | Show command history |

### Server Management

| Command | Description |
|---------|-------------|
| `server start [--port PORT]` | Start OpenBot headless server |
| `server stop` | Stop server |
| `server status` | Check availability |

### Workspace

| Command | Description |
|---------|-------------|
| `workspace set <path>` | Set workspace path |
| `workspace get` | Get current workspace |

## Architecture

This CLI uses OpenBot's native **ACP (Agent Client Protocol)** for agent communication:

- **Session persistence**: JSON file (`.openbot-cli.json`) with agent state, history
- **ACP Transport**: stdio (default) or WebSocket
- **Backend**: OpenBot server mode (`OPENBOT_SERVER=1`) or direct ACP stdio
- **REPL**: Unified interface via `repl_skin.py` with history, tab-completion

## Requirements

- Python 3.10+
- OpenBot installed (AppImage, binary, or via install script)
- Linux x86_64 with FUSE (`/dev/fuse`)
- For WebSocket ACP: `pip install websockets`

## Testing

### Run all tests (including conditional E2E)

```bash
cd agent-harness
python -m pytest cli_anything/openbot/tests/ -v
```

### Test breakdown

```bash
# Unit tests only (always run)
python -m pytest cli_anything/openbot/tests/test_core.py -v

# CLI subprocess tests (always run)
python -m pytest cli_anything/openbot/tests/test_cli_subprocess.py -v

# Full E2E tests (skipped if OpenBot/FUSE not available)
python -m pytest cli_anything/openbot/tests/test_full_e2e.py -v -s
```

### Automated setup & verification (Linux x86_64)

```bash
bash scripts/setup_and_verify_linux.sh
```

This script validates the environment, installs OpenBot, installs the CLI, runs all tests, and executes a smoke test with real OpenBot.

## License

Apache-2.0 — Generated by CLI-Anything