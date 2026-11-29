#!/usr/bin/env bash
# Build the patched Inkling engine image (see engine/Dockerfile). About 10 minutes; needs Docker and network access.
#
#   ./scripts/build-engine.sh                 # RTX 30 (sm_86) only
#   CUDA_ARCHS="86;89" ./scripts/build-engine.sh
set -euo pipefail

cd "$(dirname "$0")/.."

IMAGE_TAG="${IMAGE_TAG:-inkling-strata:0.2.23-cuda13-vramtune}"
CUDA_ARCHS="${CUDA_ARCHS:-86}"

docker build \
  --build-arg "CUDA_ARCHS=${CUDA_ARCHS}" \
  -t "${IMAGE_TAG}" \
  -f engine/Dockerfile engine

echo
echo "Built ${IMAGE_TAG}."
echo "Use it by setting STRATA_IMAGE=${IMAGE_TAG} in .env, then: docker compose up -d"
