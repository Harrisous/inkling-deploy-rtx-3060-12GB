#!/bin/sh
# ./run-fork.sh <ctx> [plain|dspark] [think|nothink]   -> container "llamacpp-bench" on 127.0.0.1:8091
# nothink: the branch ignores reasoning_effort "none" for this template (it drops the variable, so the prompt says
# "Thinking effort level: 0.9"), and the 2-bit model opens a thinking block even at level 0. So: level 0 is set as the
# server default and the <|content_thinking|> token (200008) is banned. Run bench.py with --effort "" against it.
set -e
D=$(cd "$(dirname "$0")/../../data/llamacpp" && pwd); CTX=$1; MODE=${2:-plain}; THINK=${3:-think}
set -- -m /models/fork-q2/Inkling-2-Mini-Q2K-Q2_0.gguf -ngl 99 -fa on -ctk q8_0 -ctv q8_0 -c "$CTX" -np 1 \
       --backend-sampling --host 0.0.0.0 --port 8080 --alias inkling-mini
ENVS="-e LLAMA_INKLING_CTRL_F16=1 -e IK_BATCH_MESSAGES=1 -e IK_SEGMENTED_IQ4=1 -e IK_SEGMENTED_Q6=1 -e IK_MIX_SPECIALIZE=1 -e IK_CTRL_APPLY8=1"
if [ "$MODE" = dspark ]; then
  ENVS="$ENVS -e IK_MR=1 -e LLAMA_DSPARK_ADAPTIVE=${ADAPTIVE:-1}"
  set -- "$@" --spec-type draft-dspark --spec-draft-model "/models/dspark/${DRAFTER:-dspark-Inkling-2-Mini-Q8_0_Old.gguf}" \
         --spec-draft-n-max 3 --spec-draft-p-min 0
fi
if [ "$THINK" = nothink ]; then
  set -- "$@" --chat-template-kwargs '{"reasoning_effort":"none"}' --logit-bias 200008-100
fi
docker rm -f llamacpp-bench >/dev/null 2>&1 || true
docker run -d --name llamacpp-bench --gpus '"device=0"' --user 1000:1000 -p 127.0.0.1:8091:8080 $ENVS $EXTRA_ENVS \
  -v "$D/src/llama.cpp-inkling-3090:/src:ro" -v "$D:/models:ro" \
  llamacpp-build:cuda13 /src/build/bin/llama-server "$@"
