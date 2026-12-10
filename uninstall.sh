#!/usr/bin/env bash
set -euo pipefail
TARGET_DIR="${HOME}/.gemini/config/plugins/sidebar-sync"
if [ -d "${TARGET_DIR}" ]; then
  rm -rf "${TARGET_DIR}"
  echo "Removed ${TARGET_DIR}"
else
  echo "Plugin directory not found: ${TARGET_DIR}"
fi
