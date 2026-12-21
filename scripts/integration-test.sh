#!/usr/bin/env bash
set -euo pipefail

# Real Home Assistant Core integration smoke test for Lumina Mood.
#
# - Clones Home Assistant Core into an external cache directory (NEVER inside this repo).
# - If already cloned, performs a fast shallow fetch + reset instead of re-cloning.
# - Reuses a cached Python 3.14+ virtualenv and skips pip install when HA commit is unchanged.
# - Installs custom_components/lumina_mood into an ephemeral temp /config directory,
#   boots pristine Home Assistant Core, verifies zero errors/warnings, tests live
#   multi-area discovery, HA Labels, services, config/options flow, MainThread
#   responsiveness under a 200-event registry burst, and clean unload/shutdown.

usage() {
  cat <<'EOF'
Usage: scripts/integration-test.sh [options]

Options:
  --no-update        Skip `git fetch` on the cached Home Assistant Core checkout
  --ref <git-ref>    Git branch or tag of home-assistant/core (default: master)
  --cache-dir <dir>  External cache dir (default: ~/.cache/ha-lumina-mood)
  --python <bin>     Python >=3.14 executable to use
  --keep-config      Keep temporary HA /config directory after run for inspection
  -h, --help         Show this help
EOF
}

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CACHE_DIR="${HA_TEST_CACHE_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/ha-lumina-mood}"
HA_REF="${HA_CORE_REF:-master}"
DO_UPDATE=1
KEEP_CONFIG=0
PYTHON_BIN="${HA_PYTHON_BIN:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-update)
      DO_UPDATE=0
      shift
      ;;
    --ref)
      HA_REF="${2:-}"
      shift 2
      ;;
    --cache-dir)
      CACHE_DIR="${2:-}"
      shift 2
      ;;
    --python)
      PYTHON_BIN="${2:-}"
      shift 2
      ;;
    --keep-config)
      KEEP_CONFIG=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
done

# Safety guard: ensure CACHE_DIR is never tracked inside this repository
case "$CACHE_DIR" in
  "$REPO_ROOT"|"$REPO_ROOT"/*)
    echo "Refusing to store Home Assistant Core inside the git repo ($CACHE_DIR)." >&2
    echo "Use an external directory like ~/.cache/ha-lumina-mood." >&2
    exit 1
    ;;
esac

# Locate Python 3.14+ (required by Home Assistant Core 2026.x)
find_python() {
  local candidates=()
  if [[ -n "$PYTHON_BIN" ]]; then
    candidates+=("$PYTHON_BIN")
  fi
  candidates+=(
    "/opt/homebrew/opt/python@3.14/bin/python3.14"
    "/usr/local/opt/python@3.14/bin/python3.14"
    "python3.14"
    "python3"
  )
  for cand in "${candidates[@]}"; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 14, 2) else 1)' 2>/dev/null; then
        command -v "$cand"
        return 0
      fi
    fi
  done
  return 1
}

if ! PYTHON_BIN="$(find_python)"; then
  echo "Error: Home Assistant Core requires Python >= 3.14.2." >&2
  echo "On macOS, install it with: brew install python@3.14" >&2
  exit 1
fi

echo "==> Using Python: $("$PYTHON_BIN" --version) ($PYTHON_BIN)"
echo "==> Cache dir:    $CACHE_DIR"

mkdir -p "$CACHE_DIR"
HA_CORE_DIR="$CACHE_DIR/ha-core"
VENV_DIR="$CACHE_DIR/venv"
SHA_FILE="$CACHE_DIR/.installed_sha"

# 1. Pull or update Home Assistant Core (shallow clone for speed)
if [[ ! -d "$HA_CORE_DIR/.git" ]] || ! git -C "$HA_CORE_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "==> Cloning Home Assistant Core ($HA_REF, shallow) into $HA_CORE_DIR..."
  rm -rf "$HA_CORE_DIR"
  git clone --depth 1 --branch "$HA_REF" https://github.com/home-assistant/core.git "$HA_CORE_DIR"
elif [[ "$DO_UPDATE" -eq 1 ]]; then
  echo "==> Updating cached Home Assistant Core ($HA_REF)..."
  git -C "$HA_CORE_DIR" fetch --depth 1 origin "$HA_REF"
  git -C "$HA_CORE_DIR" reset --hard FETCH_HEAD
else
  echo "==> Reusing cached Home Assistant Core (--no-update)"
fi

CURRENT_SHA="$(git -C "$HA_CORE_DIR" rev-parse HEAD)"
echo "==> Home Assistant Core commit: ${CURRENT_SHA:0:12}"

# 2. Create or recreate virtualenv if missing, broken (e.g. dangling symlink after
#    a Python patch upgrade on CI or Homebrew), or bound to a different Python install.
EXPECTED_PY_ID="$("$PYTHON_BIN" -c 'import os, sys; print(sys.version_info[:3], os.path.realpath(sys.base_prefix))')"

venv_is_healthy() {
  [[ -x "$VENV_DIR/bin/python" && -x "$VENV_DIR/bin/pip" ]] || return 1
  local venv_py_id
  venv_py_id="$("$VENV_DIR/bin/python" -c 'import os, sys; print(sys.version_info[:3], os.path.realpath(sys.base_prefix))' 2>/dev/null)" || return 1
  [[ "$venv_py_id" == "$EXPECTED_PY_ID" ]] || return 1
  "$VENV_DIR/bin/pip" --version >/dev/null 2>&1 || return 1
}

if ! venv_is_healthy; then
  if [[ -e "$VENV_DIR" || -L "$VENV_DIR" ]]; then
    echo "==> Removing stale or broken virtualenv at $VENV_DIR..."
    rm -rf "$VENV_DIR"
  fi
  rm -f "$SHA_FILE"
  echo "==> Creating virtualenv at $VENV_DIR..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
  "$VENV_DIR/bin/pip" install --upgrade pip wheel setuptools
fi

INSTALLED_SHA=""
if [[ -f "$SHA_FILE" ]]; then
  INSTALLED_SHA="$(cat "$SHA_FILE")"
fi

if [[ "$INSTALLED_SHA" != "$CURRENT_SHA" ]] || ! "$VENV_DIR/bin/python" -c "import homeassistant, hass_frontend" 2>/dev/null; then
  echo "==> Installing Home Assistant Core into cached venv (first run or update)..."
  "$VENV_DIR/bin/pip" install --upgrade -r "$HA_CORE_DIR/requirements.txt"
  "$VENV_DIR/bin/pip" install --no-deps -e "$HA_CORE_DIR"
  # Install exact matching frontend package so HA Core boots in normal mode (not recovery mode)
  FRONTEND_REQ="$("$VENV_DIR/bin/python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["requirements"][0])' "$HA_CORE_DIR/homeassistant/components/frontend/manifest.json")"
  "$VENV_DIR/bin/pip" install --quiet "$FRONTEND_REQ"
  "$VENV_DIR/bin/pip" install --quiet fnv-hash-fast lru-dict sqlalchemy aiohttp-fast-zlib >/dev/null 2>&1 || true
  printf '%s' "$CURRENT_SHA" > "$SHA_FILE"
else
  echo "==> Cached Home Assistant Core venv is up to date (skipping pip install)"
fi

# 3. Create ephemeral pristine Home Assistant /config directory
TMP_CONFIG="$(mktemp -d "${TMPDIR:-/tmp}/ha-lumina-test.XXXXXX")"
cleanup() {
  if [[ "$KEEP_CONFIG" -eq 1 ]]; then
    echo "==> Keeping temp config dir: $TMP_CONFIG"
  else
    rm -rf "$TMP_CONFIG"
  fi
}
trap cleanup EXIT

mkdir -p "$TMP_CONFIG/custom_components"
cp -R "$REPO_ROOT/custom_components/lumina_mood" "$TMP_CONFIG/custom_components/lumina_mood"

echo "==> Running live Home Assistant Core integration verification..."
"$VENV_DIR/bin/python" "$REPO_ROOT/scripts/verify_ha_startup.py" --config "$TMP_CONFIG" --phase setup
"$VENV_DIR/bin/python" "$REPO_ROOT/scripts/verify_ha_startup.py" --config "$TMP_CONFIG" --phase cold-restart
