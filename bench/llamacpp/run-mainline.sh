#!/bin/sh
# ./run-mainline.sh <ctx> [plain|dflash2|dspark]   -> container "llamacpp-bench" on 127.0.0.1:8091 (mainline b12826)
set -e
D=$(cd "$(dirname "$0")/../../data/llamacpp" && pwd); CTX=$1; MODE=${2:-plain}
set -- -m /models/unsloth-q2/Inkling-2-Mini-UD-Q2_K_XL.gguf -ngl 99 -fa on -ctk q8_0 -ctv q8_0 -c "$CTX" -np 1 \
       --host 0.0.0.0 --port 8080 --alias inkling-mini
case "$MODE" in
  dflash2) set -- "$@" --spec-type draft-dflash2 --spec-draft-model /models/dflash2/Inkling-2-Mini-DFlash2-Draft-Q8_0.gguf --spec-draft-ngl 99 ;;
  dspark)  set -- "$@" --spec-type draft-dspark --spec-draft-model /models/dspark/dspark-Inkling-2-Mini-Q8_0.gguf --spec-draft-ngl 99 --spec-draft-n-max 3 ;;
esac
docker rm -f llamacpp-bench >/dev/null 2>&1 || true
docker run -d --name llamacpp-bench --gpus '"device=0"' --user 1000:1000 -p 127.0.0.1:8091:8080 -v "$D:/models:ro" \
  ghcr.io/ggml-org/llama.cpp:server-cuda13-b12826 "$@" $EXTRA_ARGS
