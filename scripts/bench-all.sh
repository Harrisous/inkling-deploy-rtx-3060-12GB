#!/usr/bin/env bash
# Benchmark every configuration this repository documents, one after another, on this computer.
# Each one is started through docker compose (the way a user starts it), checked, timed and stopped.
#
#   ./scripts/bench-all.sh                 # all four (about 12 minutes)
#   ./scripts/bench-all.sh patched stock   # only these
#
# Results: bench/results/<name>.json (numbers) and bench/results/<name>.engine.txt (what the engine placed where).
# Stop your own `docker compose up` first: only one model fits the card.
set -uo pipefail

cd "$(dirname "$0")/.."
mkdir -p bench/results

LONGS="${LONGS:-4000,12000,24000}"
ROUNDS="${ROUNDS:-3}"

# name | compose file | settings that differ from .env (empty value = let the engine decide)
CONFIGS=(
  "baseline|docker-compose.stock.yml|KV= DRAFTING=auto STRATA_SET_STOCK="
  "stock|docker-compose.stock.yml|"
  "patched|docker-compose.yml|"
  "patched-short|docker-compose.yml|STRATA_SET=draft=on vram-experts-gb=7.35 ram-experts-gb=off STRATA_INK_HYBRID_RESERVE_MIB=2300 STRATA_INK_KV_WS_RESERVE_MIB=1332 STRATA_INK_VERIFY_SHARED_KV=1 STRATA_INK_DFLASH2_CTX_COST_START=window"
)

want=("$@")
picked() {
  [ "${#want[@]}" -eq 0 ] && return 0
  for w in "${want[@]}"; do [ "$w" = "$1" ] && return 0; done
  return 1
}

if docker ps --format '{{.Names}}' | grep -qx "${CONTAINER_NAME:-inkling-2-mini}"; then
  echo "A container named ${CONTAINER_NAME:-inkling-2-mini} is running. Stop it first: docker compose down" >&2
  exit 1
fi

for entry in "${CONFIGS[@]}"; do
  IFS='|' read -r name file overrides <<<"$entry"
  picked "$name" || continue
  echo
  echo "=================== $name ($file) ==================="
  # Each configuration gets its own preset, so no setting of one start can reach the next.
  envs=("PRESET=bench-$name")
  case "$overrides" in
    "") ;;
    STRATA_SET=*) envs+=("$overrides") ;;                    # one value with spaces in it
    *) for kv in $overrides; do envs+=("$kv"); done ;;       # several NAME=value words
  esac
  compose() { env "${envs[@]}" docker compose -f "$file" "$@"; }

  compose up -d 2>&1 | tail -1
  if ! python3 scripts/bench.py --wait 900 --check --quiet --out "bench/results/$name.sanity.json" --label "$name"; then
    echo "[$name] the sanity check failed or the server did not come up; its log follows." >&2
    compose logs --no-log-prefix 2>&1 | tail -20 >&2
    compose down 2>&1 | tail -1
    continue
  fi
  log="${DATA_DIR:-./data}/state/strata/launch/bench-$name.engine.log"
  {
    echo "# $name: what the engine placed where (from its own start-up log)"
    grep -E "engine started|experts=|KV Offload|memory:|DFlash 2|Drafting|SHARED_KV|not loaded" "$log" 2>/dev/null \
      | tail -8 \
      | sed -e 's#/data/Strata-data/models/inkling-2-mini/##g' -e 's#/opt/strata/components/shapes/inkling2/engine/[^/]*/##'
    echo "# nvidia-smi: $(nvidia-smi --query-gpu=name,memory.used,memory.total,pcie.link.gen.current,pcie.link.width.current --format=csv,noheader)"
  } > "bench/results/$name.engine.txt"
  cat "bench/results/$name.engine.txt" | cut -c1-200
  python3 scripts/bench.py --rounds "$ROUNDS" --long-tokens "$LONGS" --label "$name" --out "bench/results/$name.json" --quiet
  compose down 2>&1 | tail -1
done

echo
echo "Done. Results are in bench/results/."
