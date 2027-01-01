#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
chmod +x "$ROOT_DIR/bin/society" "$ROOT_DIR/bin/society.py"
exec python3 "$ROOT_DIR/bin/society.py" setup "$@"
