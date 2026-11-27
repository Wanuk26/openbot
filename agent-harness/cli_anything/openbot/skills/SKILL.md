---
name: >-
  cli-anything-openbot
description: >-
  Command-line interface for Openbot
---

# cli-anything-openbot



## Installation

This CLI is installed as part of the cli-anything-openbot package:

```bash
pip install cli-anything-openbot
```

**Prerequisites:**
- Python 3.10+
- openbot must be installed on your system


## Usage

### Basic Commands

```bash
# Show help
cli-anything-openbot --help

# Start interactive REPL mode
cli-anything-openbot

# Create a new project
cli-anything-openbot project new -o project.json

# Run with JSON output (for agent consumption)
cli-anything-openbot --json project info -p project.json
```

### REPL Mode

When invoked without a subcommand, the CLI enters an interactive REPL session:

```bash
cli-anything-openbot
# Enter commands interactively with tab-completion and history
```


## Command Groups


### Cli

OpenBot CLI - Manage agents and workspaces from the command line.
    
    Run without a subcommand to enter interactive REPL mode.

| Command | Description |
|---------|-------------|

| `repl` | Enter interactive REPL mode. |



### Agent

Agent management commands.

| Command | Description |
|---------|-------------|

| `create` | Create a new agent. |

| `list` | List all agents. |

| `get` | Get agent details. |

| `activate` | Set active agent. |

| `remove` | Remove an agent. |

| `message` | Send message to agent via ACP. |



### Session

Session management commands.

| Command | Description |
|---------|-------------|

| `info` | Show session info. |

| `save` | Save session to file. |

| `history` | Show command history. |



### Server

OpenBot server commands.

| Command | Description |
|---------|-------------|

| `start` | Start OpenBot server (headless). |

| `stop` | Stop OpenBot server. |

| `status` | Check server status. |



### Workspace

Workspace management commands.

| Command | Description |
|---------|-------------|

| `set` | Set workspace path. |

| `get` | Get current workspace path. |




## Examples


### Create a New Project

Create a new openbot project file.

```bash
cli-anything-openbot project new -o myproject.json
# Or with JSON output for programmatic use
cli-anything-openbot --json project new -o myproject.json
```


### Interactive REPL Session

Start an interactive session with undo/redo support.

```bash
cli-anything-openbot
# Enter commands interactively
# Use 'help' to see available commands
# Use 'undo' and 'redo' for history navigation
```


## State Management

The CLI maintains session state with:

- **Undo/Redo**: Up to 50 levels of history
- **Project persistence**: Save/load project state as JSON
- **Session tracking**: Track modifications and changes

## Output Formats

All commands support dual output modes:

- **Human-readable** (default): Tables, colors, formatted text
- **Machine-readable** (`--json` flag): Structured JSON for agent consumption

```bash
# Human output
cli-anything-openbot project info -p project.json

# JSON output for agents
cli-anything-openbot --json project info -p project.json
```

## For AI Agents

When using this CLI programmatically:

1. **Always use `--json` flag** for parseable output
2. **Check return codes** - 0 for success, non-zero for errors
3. **Parse stderr** for error messages on failure
4. **Use absolute paths** for all file operations
5. **Verify outputs exist** after export operations

## More Information

- Full documentation: See README.md in the package
- Test coverage: See TEST.md in the package
- Methodology: See HARNESS.md in the cli-anything-plugin

## Version

1.0.0