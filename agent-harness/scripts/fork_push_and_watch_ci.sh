#!/usr/bin/env bash
# fork_push_and_watch_ci.sh
# Complete automation: fork nightly-labs/openbot, push to fork, trigger CI, watch run
# Run after: gh auth login

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

REPO_ROOT="/data/data/com.termux/files/home/openbot"
UPSTREAM_REPO="nightly-labs/openbot"
WORKFLOW_NAME="e2e-linux.yml"

log_info() { echo -e "${BLUE}[INFO]${NC} $*"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# Check gh auth
check_gh_auth() {
    if ! gh auth status &>/dev/null; then
        log_error "GitHub CLI not authenticated. Run: gh auth login"
        return 1
    fi
    log_success "GitHub CLI authenticated"
    return 0
}

# Configure git remotes
configure_remotes() {
    cd "$REPO_ROOT"
    
    log_info "Configuring git remotes..."
    
    # Ensure upstream points to nightly-labs/openbot
    if git remote get-url upstream &>/dev/null; then
        git remote set-url upstream "https://github.com/nightly-labs/openbot.git"
    else
        git remote add upstream "https://github.com/nightly-labs/openbot.git"
    fi
    log_success "Upstream configured: $(git remote get-url upstream)"
    
    # Check if origin is already a fork (not nightly-labs)
    local origin_url=$(git remote get-url origin 2>/dev/null || echo "")
    if [[ "$origin_url" == *"nightly-labs/openbot"* ]]; then
        log_warn "Origin points to upstream. Will fork..."
        return 0
    fi
    
    log_success "Origin already configured: $origin_url"
    return 0
}

# Fork repository if needed
fork_repo() {
    log_info "Forking $UPSTREAM_REPO..."
    
    # Check if fork already exists
    if gh repo view --json nameWithOwner -q ".nameWithOwner" 2>/dev/null | grep -q "$(gh api user -q .login)/openbot"; then
        log_success "Fork already exists"
        return 0
    fi
    
    # Create fork with origin remote
    if gh repo fork "$UPSTREAM_REPO" --remote=true --remote-name=origin --clone=false; then
        log_success "Fork created and origin remote set"
    else
        log_error "Failed to create fork"
        return 1
    fi
}

# Push to origin
push_to_origin() {
    cd "$REPO_ROOT"
    
    log_info "Pushing to origin main..."
    
    if git push -u origin main; then
        log_success "Push successful"
    else
        log_error "Push failed"
        return 1
    fi
}

# Trigger workflow
trigger_workflow() {
    cd "$REPO_ROOT"
    
    log_info "Triggering workflow: $WORKFLOW_NAME..."
    
    if gh workflow run "$WORKFLOW_NAME" --ref main; then
        log_success "Workflow triggered"
    else
        log_error "Failed to trigger workflow"
        return 1
    fi
}

# Watch workflow run
watch_workflow() {
    cd "$REPO_ROOT"
    
    log_info "Waiting for workflow run to start..."
    sleep 10
    
    log_info "Watching workflow run (Ctrl+C to stop watching, run continues)..."
    
    # Get the latest run ID for this workflow
    local run_id
    for i in {1..30}; do
        run_id=$(gh run list --workflow="$WORKFLOW_NAME" --limit=1 --json databaseId -q '.[0].databaseId' 2>/dev/null || echo "")
        if [[ -n "$run_id" ]]; then
            break
        fi
        sleep 5
    done
    
    if [[ -z "$run_id" ]]; then
        log_error "Could not find workflow run"
        return 1
    fi
    
    log_info "Found run ID: $run_id"
    log_info "Starting gh run watch..."
    
    # Watch the run
    gh run watch "$run_id"
}

# Main execution
main() {
    echo "=========================================="
    echo "  Fork, Push, CI Trigger & Watch"
    echo "=========================================="
    echo
    
    if ! check_gh_auth; then
        exit 1
    fi
    
    if ! configure_remotes; then
        exit 1
    fi
    
    if ! fork_repo; then
        exit 1
    fi
    
    if ! push_to_origin; then
        exit 1
    fi
    
    if ! trigger_workflow; then
        exit 1
    fi
    
    if ! watch_workflow; then
        exit 1
    fi
    
    log_success "CI run completed"
}

main "$@"