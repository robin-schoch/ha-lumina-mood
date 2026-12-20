#!/usr/bin/env bash
set -euo pipefail

# Upgrade the Lumina Mood integration on a live Home Assistant instance via
# the built-in Marketplace / HACS `update.install` service, restart HA, and
# verify the new version and frontend card JS are live.
#
# Credentials are read from environment variables or a gitignored `.env.local`
# / `.env` file in the repository root:
#   HA_URL="https://homeassistant.example.com"
#   HA_TOKEN="<long-lived-access-token>"
#   HA_UPDATE_ENTITY="update.lumina_mood"   # optional

usage() {
  cat <<'EOF'
Usage: scripts/upgrade-ha.sh [options]

Options:
  --version <ver>       Target release tag to install (default: v<manifest.json version>)
  --latest              Install HA's currently known latest version (omit explicit version)
  --url <url>           Home Assistant base URL (or set HA_URL)
  --token <token>       Home Assistant Long-Lived Access Token (or set HA_TOKEN)
  --entity <entity_id>  Update entity ID (default: update.lumina_mood)
  --no-restart          Install the update without restarting Home Assistant
  --wait-timeout <sec>  Max seconds to wait for HA restart (default: 180)
  --dry-run             Show planned actions without modifying Home Assistant
  -h, --help            Show this help

Environment / .env.local:
  HA_URL                Home Assistant base URL (e.g. https://ha.example.com)
  HA_TOKEN              Home Assistant Long-Lived Access Token
  HA_UPDATE_ENTITY      Update entity ID (default: update.lumina_mood)
EOF
}

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Load optional gitignored .env.local / .env without overwriting existing env vars
load_env_file() {
  local file="$1"
  [[ -f "$file" ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$line" || "$line" == \#* ]] && continue
    [[ "$line" == *=* ]] || continue
    local key="${line%%=*}"
    local val="${line#*=}"
    key="${key%"${key##*[![:space:]]}"}"
    # Strip optional matching single/double quotes
    if [[ "$val" =~ ^\"(.*)\"$ ]]; then
      val="${BASH_REMATCH[1]}"
    elif [[ "$val" =~ ^\'(.*)\'$ ]]; then
      val="${BASH_REMATCH[1]}"
    fi
    if [[ -z "${!key:-}" ]]; then
      export "$key=$val"
    fi
  done < "$file"
}

load_env_file "$REPO_ROOT/.env.local"
load_env_file "$REPO_ROOT/.env"

HA_URL="${HA_URL:-}"
HA_TOKEN="${HA_TOKEN:-}"
ENTITY_ID="${HA_UPDATE_ENTITY:-update.lumina_mood}"
TARGET_VERSION=""
USE_LATEST=0
DO_RESTART=1
WAIT_TIMEOUT=180
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --version)
      TARGET_VERSION="${2:-}"
      shift 2
      ;;
    --latest)
      USE_LATEST=1
      shift
      ;;
    --url)
      HA_URL="${2:-}"
      shift 2
      ;;
    --token)
      HA_TOKEN="${2:-}"
      shift 2
      ;;
    --entity)
      ENTITY_ID="${2:-}"
      shift 2
      ;;
    --no-restart)
      DO_RESTART=0
      shift
      ;;
    --wait-timeout)
      WAIT_TIMEOUT="${2:-}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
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

MANIFEST_PATH="$REPO_ROOT/custom_components/lumina_mood/manifest.json"
MANIFEST_VERSION="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$MANIFEST_PATH")"

if [[ "$USE_LATEST" -eq 0 ]]; then
  if [[ -z "$TARGET_VERSION" ]]; then
    TARGET_VERSION="v${MANIFEST_VERSION#v}"
  elif [[ "$TARGET_VERSION" != v* ]]; then
    TARGET_VERSION="v${TARGET_VERSION}"
  fi
fi

if [[ -z "$HA_URL" || -z "$HA_TOKEN" ]]; then
  echo "Error: HA_URL and HA_TOKEN are required." >&2
  echo >&2
  echo "Set them in your environment or create $REPO_ROOT/.env.local (gitignored):" >&2
  echo '  HA_URL="https://your-ha-host"' >&2
  echo '  HA_TOKEN="your-long-lived-access-token"' >&2
  exit 1
fi

HA_URL="${HA_URL%/}"

ha_api() {
  local method="$1"
  local path="$2"
  local body="${3:-}"
  if [[ -n "$body" ]]; then
    curl -fsS -X "$method" \
      -H "Authorization: Bearer $HA_TOKEN" \
      -H "Content-Type: application/json" \
      -d "$body" \
      "${HA_URL}${path}"
  else
    curl -fsS -X "$method" \
      -H "Authorization: Bearer $HA_TOKEN" \
      "${HA_URL}${path}"
  fi
}

read_update_state() {
  ha_api GET "/api/states/${ENTITY_ID}" | python3 -c '
import json, sys
data = json.load(sys.stdin)
attrs = data.get("attributes", {})
print(f"{data.get(\"state\", \"\")} {attrs.get(\"installed_version\", \"\")} {attrs.get(\"latest_version\", \"\")}")
'
}

echo "Checking ${ENTITY_ID} on ${HA_URL}..."
read -r cur_state cur_installed cur_latest <<< "$(read_update_state)"
echo "  Current: installed=${cur_installed:-unknown}, latest=${cur_latest:-unknown}, state=${cur_state:-unknown}"

if [[ "$USE_LATEST" -eq 1 ]]; then
  echo "  Target:  latest (${cur_latest:-from HA})"
  PAYLOAD="$(python3 -c 'import json, sys; print(json.dumps({"entity_id": sys.argv[1]}))' "$ENTITY_ID")"
else
  echo "  Target:  ${TARGET_VERSION}"
  PAYLOAD="$(python3 -c 'import json, sys; print(json.dumps({"entity_id": sys.argv[1], "version": sys.argv[2]}))' "$ENTITY_ID" "$TARGET_VERSION")"
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] Would call POST /api/services/update/install with ${PAYLOAD}"
  if [[ "$DO_RESTART" -eq 1 ]]; then
    echo "[dry-run] Would call POST /api/services/homeassistant/restart and wait up to ${WAIT_TIMEOUT}s"
  fi
  exit 0
fi

echo "Installing update via update.install..."
ha_api POST "/api/services/update/install" "$PAYLOAD" >/dev/null

read -r post_state post_installed post_latest <<< "$(read_update_state)"
echo "  Installed version now: ${post_installed:-unknown} (latest=${post_latest:-unknown})"

if [[ "$USE_LATEST" -eq 0 && "$post_installed" != "$TARGET_VERSION" ]]; then
  echo "Error: expected installed_version=${TARGET_VERSION}, got ${post_installed:-unknown}" >&2
  exit 1
fi

if [[ "$DO_RESTART" -eq 0 ]]; then
  echo "Skipping restart (--no-restart). Restart Home Assistant to load the new code."
  exit 0
fi

echo "Restarting Home Assistant..."
# HA drops HTTP connections / returns 502 as soon as shutdown starts; tolerate transport errors.
curl -sS --max-time 15 -X POST \
  -H "Authorization: Bearer $HA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}' \
  "${HA_URL}/api/services/homeassistant/restart" >/dev/null || true

echo "Waiting for Home Assistant to come back online (timeout: ${WAIT_TIMEOUT}s)..."
start_sec=$SECONDS
deadline=$((start_sec + WAIT_TIMEOUT))
saw_down=0
sleep 3

while (( SECONDS < deadline )); do
  http_code="$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' \
    -H "Authorization: Bearer $HA_TOKEN" \
    "${HA_URL}/api/" || echo "000")"
  if [[ "$http_code" != "200" ]]; then
    saw_down=1
  elif [[ "$saw_down" -eq 1 || $((SECONDS - start_sec)) -ge 10 ]]; then
    # Verify Lumina Mood card JS and update entity are live
    raw_ver="${post_installed#v}"
    card_ok=0
    if [[ -n "$raw_ver" ]]; then
      card_js="$(curl -fsS --max-time 5 \
        -H "Authorization: Bearer $HA_TOKEN" \
        "${HA_URL}/lumina_mood/lumina-mood-card.js?v=${raw_ver}" 2>/dev/null || true)"
      if [[ "$card_js" == *"CARD_VERSION = \"${raw_ver}\""* ]]; then
        card_ok=1
      fi
    else
      card_ok=1
    fi

    if [[ "$card_ok" -eq 1 ]]; then
      echo "Home Assistant is back online!"
      echo "  Verified: ${ENTITY_ID} = ${post_installed}, card JS = ${raw_ver}"
      exit 0
    fi
  fi
  sleep 3
done

echo "Error: timed out after ${WAIT_TIMEOUT}s waiting for Home Assistant to finish restarting." >&2
exit 1
