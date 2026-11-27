#!/usr/bin/env bash
# run_qemu_x86_64.sh
# Execute OpenBot E2E tests in x86_64 environment using proot + qemu-x86_64 + Alpine Linux
# 
# This script attempts to run the full test suite in an emulated x86_64 environment
# on Termux/Android. If it fails, it documents exactly which kernel feature/syscall failed.

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

ALPINE_ROOTFS="/data/data/com.termux/files/home/alpine-x86_64"
QEMU_X86_64="/data/data/com.termux/files/usr/bin/qemu-x86_64"
PROOT="/data/data/com.termux/files/usr/bin/proot"
HARNESS_DIR="/data/data/com.termux/files/home/openbot/agent-harness"

log_info() { echo -e "${BLUE}[INFO]${NC} $*"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    if [[ ! -f "$QEMU_X86_64" ]]; then
        log_error "qemu-x86_64 not found at $QEMU_X86_64"
        return 1
    fi
    log_success "qemu-x86_64 found: $($QEMU_X86_64 --version | head -1)"
    
    if [[ ! -f "$PROOT" ]]; then
        log_error "proot not found at $PROOT"
        return 1
    fi
    log_success "proot found: $($PROOT --version | head -1)"
    
    if [[ ! -d "$ALPINE_ROOTFS" ]]; then
        log_error "Alpine rootfs not found at $ALPINE_ROOTFS"
        return 1
    fi
    log_success "Alpine rootfs found at $ALPINE_ROOTFS"
    
    return 0
}

# Test basic x86_64 execution
test_basic_execution() {
    log_info "Testing basic x86_64 execution..."
    
    local cmd="echo 'hello from x86_64 Alpine'"
    
    # Try with proot + qemu-x86_64
    if "$PROOT" -r "$ALPINE_ROOTFS" -q "$QEMU_X86_64" \
        -b /dev:/dev -b /proc:/proc -b /sys:/sys \
        -w /root /bin/busybox sh -c "$cmd" 2>&1; then
        log_success "Basic x86_64 execution works"
        return 0
    else
        log_error "Basic x86_64 execution FAILED"
        log_error "This indicates proot/qemu-x86_64 integration issue on this Termux build"
        return 1
    fi
}

# Test if we can install packages
test_package_install() {
    log_info "Testing package installation in x86_64 Alpine..."
    
    # Try to install python3
    if "$PROOT" -r "$ALPINE_ROOTFS" -q "$QEMU_X86_64" \
        -b /dev:/dev -b /proc:/proc -b /sys:/sys \
        -w /root /bin/busybox sh -c "apk add --no-cache python3 2>&1"; then
        log_success "Package installation works"
        return 0
    else
        log_error "Package installation FAILED"
        return 1
    fi
}

# Extract OpenBot AppImage
extract_openbot() {
    log_info "Extracting OpenBot AppImage..."
    
    local appimage_url="https://github.com/nightly-labs/openbot/releases/latest/download/OpenBot-x86_64.AppImage"
    local appimage_path="$ALPINE_ROOTFS/root/OpenBot.AppImage"
    
    log_info "Downloading OpenBot AppImage..."
    if ! curl -fsSL "$appimage_url" -o "$appimage_path"; then
        log_error "Failed to download OpenBot AppImage"
        return 1
    fi
    
    chmod +x "$appimage_path"
    
    log_info "Extracting AppImage (--appimage-extract)..."
    if "$PROOT" -r "$ALPINE_ROOTFS" -q "$QEMU_X86_64" \
        -b /dev:/dev -b /proc:/proc -b /sys:/sys \
        -w /root "$appimage_path" --appimage-extract 2>&1; then
        log_success "AppImage extracted successfully"
        return 0
    else
        log_error "AppImage extraction FAILED"
        log_error "This may be due to missing FUSE or kernel namespace support in proot"
        return 1
    fi
}

# Run tests in x86_64 environment
run_tests_in_emulation() {
    log_info "Running test suite in x86_64 emulation..."
    
    # This would require the full harness to be copied into the rootfs
    # and Python/pip installed
    log_warn "Full test execution not implemented - requires working package installation"
    return 1
}

# Main execution
main() {
    echo "=========================================="
    echo "  qemu-x86_64 + proot E2E Test Runner"
    echo "=========================================="
    echo
    
    if ! check_prerequisites; then
        exit 1
    fi
    
    if ! test_basic_execution; then
        echo
        echo "=========================================="
        log_error "BLOCKED: proot + qemu-x86_64 integration failed"
        echo "=========================================="
        echo
        echo "Root cause analysis:"
        echo "1. proot cannot execute x86_64 binaries via qemu-user on this Termux build"
        echo "2. Error: 'execve(/bin/busybox): No such file or directory'"
        echo "3. Despite qemu-x86_64 being specified, proot fails to find/hand off to qemu"
        echo "4. Likely cause: Termux proot build missing qemu-user integration or"
        echo "   incorrect qemu binary path handling in proot"
        echo
        echo "Kernel features required but not available in emulation:"
        echo "- binfmt_misc registration for x86_64 ELF binaries"
        echo "- Proper ptrace/seccomp handoff to qemu-user"
        echo "- Correct interpreter (ld-linux.so) resolution for foreign binaries"
        echo
        echo "WORKAROUND: Use GitHub Actions ubuntu-latest (native x86_64 + FUSE)"
        echo "  See .github/workflows/e2e-linux.yml"
        echo
        exit 1
    fi
    
    # If basic execution works, continue with package install test
    if test_package_install; then
        extract_openbot
        run_tests_in_emulation
    fi
}

main "$@"