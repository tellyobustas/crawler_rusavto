#!/usr/bin/env bash

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$PROJECT_DIR/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"
STAMP_FILE="$VENV_DIR/.requirements.sha256"

cd "$PROJECT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required but was not found in PATH." >&2
  exit 1
fi

if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "Python 3.11+ is required." >&2
  exit 1
fi

compute_requirements_hash() {
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 requirements.txt | awk '{print $1}'
    return
  fi

  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum requirements.txt | awk '{print $1}'
    return
  fi

  python3 - <<'PY'
import hashlib
from pathlib import Path

print(hashlib.sha256(Path("requirements.txt").read_bytes()).hexdigest())
PY
}

ensure_env_file() {
  if [ -f ".env" ]; then
    return
  fi

  cp .env.example .env
  echo "Created .env from .env.example"
}

ensure_venv() {
  if [ -x "$VENV_PYTHON" ]; then
    return
  fi

  echo "Creating virtual environment in $VENV_DIR"
  python3 -m venv "$VENV_DIR"
}

ensure_dependencies() {
  local current_hash
  local installed_hash

  current_hash="$(compute_requirements_hash)"
  installed_hash=""

  if [ -f "$STAMP_FILE" ]; then
    installed_hash="$(cat "$STAMP_FILE")"
  fi

  if [ "$current_hash" = "$installed_hash" ]; then
    return
  fi

  echo "Installing Python dependencies"
  PIP_DISABLE_PIP_VERSION_CHECK=1 "$VENV_PYTHON" -m pip install -r requirements.txt
  printf '%s\n' "$current_hash" > "$STAMP_FILE"
}

ensure_database_if_needed() {
  case "${1:-run}" in
    run|list-runs|print-last-report)
      "$VENV_PYTHON" -m site_health init-db >/dev/null
      ;;
  esac
}

main() {
  local command_args=("$@")

  if [ "${#command_args[@]}" -eq 0 ]; then
    command_args=("run")
  fi

  ensure_env_file
  ensure_venv
  ensure_dependencies
  ensure_database_if_needed "${command_args[0]}"

  exec "$VENV_PYTHON" -m site_health "${command_args[@]}"
}

main "$@"
