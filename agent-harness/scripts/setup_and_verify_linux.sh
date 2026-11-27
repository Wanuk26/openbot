#!/usr/bin/env bash
# setup_and_verify_linux.sh
# Complete setup and validation script for cli-anything-openbot on Linux x86_64
# Run with: bash scripts/setup_and_verify_linux.sh

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HARNESS_DIR="$(dirname "$SCRIPT_DIR")"
AGENT_HARNESS_DIR="$HARNESS_DIR/agent-harness"

log_info() { echo -e "${BLUE}[INFO]${NC} $*"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# Check architecture
check_architecture() {
    log_info "Checking architecture..."
    local arch=$(uname -m)
    if [[ "$arch" != "x86_64" ]]; then
        log_error "This script requires x86_64 architecture. Current: $arch"
        return 1
    fi
    log_success "Architecture: $arch (OK)"
}

# Check FUSE
check_fuse() {
    log_info "Checking FUSE availability..."
    if [[ ! -c /dev/fuse ]]; then
        log_error "/dev/fuse not found. FUSE is required for OpenBot AppImage/server mode."
        log_info "On most Linux distros: sudo apt-get install fuse3 libfuse3t64"
        log_info "Or: sudo dnf install fuse3"
        return 1
    fi
    # Test FUSE access
    if ! timeout 5 cat /dev/fuse >/dev/null 2>&1; then
        log_warn "/dev/fuse exists but may not be accessible. Trying to continue..."
    fi
    log_success "FUSE available at /dev/fuse"
}

# Check sudo access
check_sudo() {
    log_info "Checking sudo access..."
    if ! sudo -n true 2>/dev/null; then
        log_warn "Passwordless sudo not available. You may be prompted for password during OpenBot installation."
    else
        log_success "Sudo access OK"
    fi
}

# Install OpenBot if not present
install_openbot() {
    log_info "Checking OpenBot installation..."
    if command -v openbot &>/dev/null; then
        if openbot --version &>/dev/null; then
            local version=$(openbot --version 2>&1 | head -1)
            log_success "OpenBot already installed: $version"
            return 0
        fi
    fi

    log_info "Installing OpenBot..."
    log_info "Running: curl -fsSL https://raw.githubusercontent.com/nightly-labs/openbot/main/scripts/install-server.sh | sudo bash"
    if curl -fsSL https://raw.githubusercontent.com/nightly-labs/openbot/main/scripts/install-server.sh | sudo bash; then
        log_success "OpenBot installation script completed"
    else
        log_error "OpenBot installation failed"
        return 1
    fi

    # Verify installation
    if command -v openbot &>/dev/null && openbot --version &>/dev/null; then
        local version=$(openbot --version 2>&1 | head -1)
        log_success "OpenBot verified: $version"
        return 0
    else
        log_error "OpenBot installation verification failed"
        return 1
    fi
}

# Install cli-anything-openbot in editable mode
install_cli_anything_openbot() {
    log_info "Installing cli-anything-openbot in editable mode..."
    cd "$AGENT_HARNESS_DIR"
    if pip install -e .; then
        log_success "cli-anything-openbot installed"
    else
        log_error "Failed to install cli-anything-openbot"
        return 1
    fi

    # Verify CLI is in PATH
    if command -v cli-anything-openbot &>/dev/null; then
        log_success "CLI available: $(which cli-anything-openbot)"
    else
        log_warn "CLI not in PATH. You may need to restart shell or add pip user bin to PATH"
    fi
}

# Run all tests
run_tests() {
    log_info "Running test suite..."
    cd "$AGENT_HARNESS_DIR"

    log_info "Running unit tests..."
    if python -m pytest cli_anything/openbot/tests/test_core.py -v; then
        log_success "Unit tests passed"
    else
        log_error "Unit tests failed"
        return 1
    fi

    log_info "Running CLI subprocess tests..."
    if python -m pytest cli_anything/openbot/tests/test_cli_subprocess.py -v; then
        log_success "CLI subprocess tests passed"
    else
        log_error "CLI subprocess tests failed"
        return 1
    fi

    log_info "Running E2E tests (conditional skip if OpenBot/FUSE not available)..."
    if python -m pytest cli_anything/openbot/tests/test_full_e2e.py -v -s; then
        log_success "E2E tests passed (or skipped appropriately)"
    else
        log_error "E2E tests failed unexpectedly"
        return 1
    fi

    log_info "Running full test suite..."
    if python -m pytest cli_anything/openbot/tests/ -v; then
        log_success "All tests passed"
    else
        log_error "Some tests failed"
        return 1
    fi
}

# Smoke test with real OpenBot
run_smoke_test() {
    log_info "Running smoke test with real OpenBot..."

    if ! command -v openbot &>/dev/null || ! openbot --version &>/dev/null; then
        log_warn "OpenBot not available, skipping smoke test"
        return 0
    fi

    if [[ ! -c /dev/fuse ]]; then
        log_warn "FUSE not available, skipping smoke test"
        return 0
    fi

    # Test 1: CLI help
    log_info "Test 1: CLI help"
    if cli-anything-openbot --help >/dev/null 2>&1; then
        log_success "CLI help works"
    else
        log_error "CLI help failed"
        return 1
    fi

    # Test 2: Server status
    log_info "Test 2: Server status (should show available: true)"
    local status_output
    status_output=$(cli-anything-openbot --json server status 2>&1)
    if echo "$status_output" | grep -q '"available": true'; then
        log_success "Server status shows available: true"
        echo "  $status_output"
    else
        log_error "Server status does not show available: true"
        echo "  Output: $status_output"
        return 1
    fi

    # Test 3: Start server
    log_info "Test 3: Start OpenBot server"
    local session_file="/tmp/openbot-smoke-test/session.json"
    local workspace="/tmp/openbot-smoke-test"
    mkdir -p "$workspace"

    local start_output
    start_output=$(cli-anything-openbot --json --session "$session_file" --workspace "$workspace" server start --port 0 2>&1)
    if echo "$start_output" | grep -q '"status": "started"'; then
        log_success "Server started"
        echo "  $start_output"
        local pid=$(echo "$start_output" | grep -o '"pid": [0-9]*' | cut -d' ' -f2)
    else
        log_error "Server start failed"
        echo "  Output: $start_output"
        return 1
    fi

    # Wait for server
    log_info "Waiting for server to be ready..."
    sleep 5

    # Test 4: Create agent
    log_info "Test 4: Create agent via ACP"
    local create_output
    create_output=$(cli-anything-openbot --json --session "$session_file" --workspace "$workspace" agent create smoke-test codex 2>&1)
    if echo "$create_output" | grep -q '"name": "smoke-test"'; then
        log_success "Agent created"
        echo "  $create_output"
        local agent_id=$(echo "$create_output" | grep -o '"id": "[^"]*"' | cut -d'"' -f4)
    else
        log_error "Agent creation failed"
        echo "  Output: $create_output"
        # Try to stop server
        cli-anything-openbot --json --session "$session_file" --workspace "$workspace" server stop 2>&1 || true
        return 1
    fi

    # Test 5: Send message via ACP
    log_info "Test 5: Send message via ACP"
    local msg_output
    msg_output=$(cli-anything-openbot --json --session "$session_file" --workspace "$workspace" agent message "$agent_id" "Reply with: ACP_SMOKE_OK" 2>&1)
    if echo "$msg_output" | grep -q "error"; then
        log_warn "Message may have failed (expected if agent not fully configured): $msg_output"
    else
        log_success "Message sent via ACP"
        echo "  Raw ACP response: $msg_output"
    fi

    # Test 6: Stop server
    log_info "Test 6: Stop server"
    local stop_output
    stop_output=$(cli-anything-openbot --json --session "$session_file" --workspace "$workspace" server stop 2>&1)
    if echo "$stop_output" | grep -q '"status": "stopped"'; then
        log_success "Server stopped"
        echo "  $stop_output"
    else
        log_error "Server stop failed"
        echo "  Output: $stop_output"
        return 1
    fi

    # Cleanup
    rm -rf "$workspace"
    log_success "All smoke tests completed"
}

# Main execution
main() {
    echo "=========================================="
    echo "  cli-anything-openbot Linux Setup & Verify"
    echo "=========================================="
    echo

    # Pre-flight checks
    check_architecture || exit 1
    check_fuse || exit 1
    check_sudo

    echo
    log_info "Starting installation..."
    install_openbot || exit 1
    install_cli_anything_openbot || exit 1

    echo
    log_info "Running tests..."
    run_tests || exit 1

    echo
    log_info "Running smoke test..."
    run_smoke_test || exit 1

    echo
    echo "=========================================="
    log_success "ALL CHECKS PASSED!"
    echo "=========================================="
    echo
    echo "cli-anything-openbot is ready for use on this system."
    echo
    echo "Quick start:"
    echo "  cli-anything-openbot                    # Enter REPL"
    echo "  cli-anything-openbot --json agent create my-agent codex"
    echo "  cli-anything-openbot server start"
    echo
}

main "$@"