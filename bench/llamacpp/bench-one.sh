#!/bin/sh
# ./bench-one.sh <label> <effort: "" or none> [port]   -- run from anywhere; writes bench/results/<label>.*
R=$(cd "$(dirname "$0")/../.." && pwd); L=$1; E=$2; U=http://127.0.0.1:${3:-8091}; cd "$R"
./scripts/bench.py --url $U --key none --effort "$E" --check --quiet --label "$L" --out "bench/results/$L.sanity.json"
./scripts/bench.py --url $U --key none --effort "$E" --rounds 3 --long-tokens ${LONGS:-4000,12000} --label "$L" --out "bench/results/$L.json" --quiet
{
  echo "# $L: llama-server start-up and drafter lines, then the card after the run"
  docker inspect llamacpp-bench --format '# image {{.Config.Image}}  cmd {{join .Config.Cmd " "}}'
  docker inspect llamacpp-bench --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -E '^(IK_|LLAMA_)' | tr '\n' ' ' | sed 's/^/# env /'; echo
  docker logs llamacpp-bench 2>&1 | grep -E 'build_info|n_ctx_slot|offloaded|buffer size|KV self size|spec|draft|dspark|dflash' | grep -v -E 'slot |license' | head -30 | cut -c1-220
  docker logs llamacpp-bench 2>&1 | grep -iE 'draft acceptance|acc rate|accepted' | tail -3 | cut -c1-220
  echo "# nvidia-smi: $(nvidia-smi --query-gpu=name,memory.used,memory.total,pcie.link.gen.current,pcie.link.width.current --format=csv,noheader)"
} > "bench/results/$L.engine.txt"
