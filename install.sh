#!/usr/bin/env bash
set -euo pipefail

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${HOME}/.gemini/config/plugins/sidebar-sync"

PYTHON_BIN=""
for cmd in python3 python; do
  if command -v "$cmd" >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v "$cmd")"
    break
  fi
done

if [ -z "$PYTHON_BIN" ]; then
  echo "Error: Python 3.10+ not found in PATH." >&2
  exit 1
fi

echo "Using Python: ${PYTHON_BIN}"

mkdir -p "${TARGET_DIR}/scripts" "${TARGET_DIR}/assets" "${TARGET_DIR}/skills/sidebar-sync"
cp "${SOURCE_DIR}/plugin.json" "${TARGET_DIR}/plugin.json"
cp "${SOURCE_DIR}/README.md" "${TARGET_DIR}/README.md"
cp "${SOURCE_DIR}/config.example.json" "${TARGET_DIR}/config.example.json"
cp "${SOURCE_DIR}/scripts/sidebar_sync.py" "${TARGET_DIR}/scripts/sidebar_sync.py"
cp "${SOURCE_DIR}/assets/logo.svg" "${TARGET_DIR}/assets/logo.svg"
cp "${SOURCE_DIR}/skills/sidebar-sync/SKILL.md" "${TARGET_DIR}/skills/sidebar-sync/SKILL.md"

SCRIPT_PATH="${TARGET_DIR}/scripts/sidebar_sync.py"

cat > "${TARGET_DIR}/hooks.json" <<EOF
{
  "sidebar-sync-hook": {
    "PreInvocation": [
      {
        "type": "command",
        "command": "\"${PYTHON_BIN}\" \"${SCRIPT_PATH}\" pre",
        "timeout": 10
      }
    ],
    "Stop": [
      {
        "type": "command",
        "command": "\"${PYTHON_BIN}\" \"${SCRIPT_PATH}\" stop",
        "timeout": 10
      }
    ]
  }
}
EOF

echo ""
echo "Installed sidebar-sync to: ${TARGET_DIR}"
echo "Antigravity discovers plugins automatically (no restart required)."
echo "Run doctor check: \"${PYTHON_BIN}\" \"${SCRIPT_PATH}\" --doctor"
