#!/usr/bin/env bash
# Show what the running engine put where: experts on the card / in RAM, the conversation-memory window,
# the drafter, and how much graphics memory is left. Reads the engine's own start-up log; changes nothing.
#
#   ./scripts/status.sh
set -uo pipefail

cd "$(dirname "$0")/.."

env_get() { sed -n "s/^$1=//p" .env 2>/dev/null | head -1; }
data_dir="$(env_get DATA_DIR)"; data_dir="${data_dir:-./data}"
preset="${PRESET:-$(env_get PRESET)}"; preset="${preset:-docker}"
name="$(env_get CONTAINER_NAME)"; name="${name:-inkling-2-mini}"
port="$(env_get HOST_PORT)"; port="${port:-8090}"
log="$data_dir/state/strata/launch/$preset.engine.log"

state=$(docker ps --filter "name=^${name}$" --format '{{.Status}}' 2>/dev/null)
echo "container   ${name}: ${state:-not running}"
echo "address     http://127.0.0.1:${port}/v1   (health: $(curl -fsS -m 3 "http://127.0.0.1:${port}/health" 2>/dev/null | head -c 80 || echo 'no answer'))"

if [ ! -f "$log" ]; then
  echo "engine log  $log not found (has the model been started with this preset?)"
  exit 0
fi

# only the lines of the latest start
start=$(grep -n "engine started:" "$log" | tail -1 | cut -d: -f1)
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
tail -n "+${start:-1}" "$log" > "$tmp" 2>/dev/null
pick() { grep -E "$1" "$tmp" | tail -1; }

cmd=$(pick "engine started:" | sed -e 's/.*engine started: //' -e 's#/[^ ]*/##g')
echo "engine      ${cmd}"
echo "experts     $(pick 'experts=' | sed -E 's/.*experts=([0-9]+) VRAM \/ ([0-9]+) host.*/\1 on the card, \2 in RAM/')"
echo "memory      $(pick 'KV Offload' | sed -E 's/.*global KV = ([0-9]+) VRAM \+ ([0-9]+) mapped host tokens.*/\1 tokens of conversation memory on the card, \2 in RAM/')"
drafter=$(pick 'DFlash 2 drafter on|DFlash 2 not loaded|DSpark drafter turned off')
echo "drafter     ${drafter:-not loaded (no drafter line in the log)}" | cut -c1-200
echo "free VRAM   $(pick 'memory:' | sed -E 's/.*, ([0-9]+) MiB free now.*/\1 MiB left by the engine at start/')"
echo "card        $(nvidia-smi --query-gpu=name,memory.used,memory.total,temperature.gpu --format=csv,noheader 2>/dev/null)"
