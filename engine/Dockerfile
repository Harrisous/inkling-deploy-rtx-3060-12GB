# Strata's Inkling engine (strata-inkling) built from source with this repository's patches, installed into the
# official Strata image as a local, unsigned engine package - the same thing Strata's own from-source image does
# (tools/docker/Dockerfile.src), narrowed to the one engine this deployment runs.
#
#   ./scripts/build-engine.sh          # builds inkling-strata:0.2.23-cuda13-vramtune (about 10 minutes)
#
# Why: on a 12 GiB sm_86 card the shipped engine holds back more graphics memory than it then uses, so with the
# DFlash 2 drafter loaded 300-370 of the 3,072 experts end up in system RAM. patches/ makes those fixed numbers
# settable; with none of the new variables set the engine behaves exactly as shipped.
#
# The official engine package is signed and is not modified: it is removed from this image and replaced by a
# package made with Strata's own tools/packaging/package_engine.py, which Strata lists as a local build.

ARG CUDA_IMAGE=nvidia/cuda:13.0.0-devel-ubuntu24.04
ARG STRATA_IMAGE=ghcr.io/niko1221/strata:0.2.23-cuda13

# ---- 1. compile ------------------------------------------------------------------------------------------------
FROM ${CUDA_IMAGE} AS build
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential ca-certificates cmake git ninja-build \
    && rm -rf /var/lib/apt/lists/*

ARG STRATA_REPO=https://github.com/Niko1221/Strata.git
ARG STRATA_TAG=v0.2.23
# The commit the tag pointed at when this file was written; the build stops if the tag has moved.
ARG STRATA_COMMIT=4560d03793482ef367294cfbd86a4df8d5679e72
WORKDIR /src
RUN git clone --depth 1 --branch "${STRATA_TAG}" --filter=blob:none --sparse "${STRATA_REPO}" strata \
    && cd strata \
    && git sparse-checkout set engine tools/packaging \
    && test "$(git rev-parse HEAD)" = "${STRATA_COMMIT}"

COPY patches/ /patches/
RUN cd strata && for p in /patches/*.patch; do echo "applying $p"; git apply --verbose "$p"; done

# 86 = RTX 30 (this deployment). Others: 75 = RTX 20, 80 = A100, 89 = RTX 40, 120 = RTX 50; "75;80;86;89;120" builds all.
ARG CUDA_ARCHS=86
# The same switches as Strata's release build; only the strata-inkling target is compiled.
RUN set -e; \
    real=""; for a in $(echo "$CUDA_ARCHS" | tr ';,' '  '); do real="$real;${a}-real"; done; real=${real#;}; \
    last=$(echo "$CUDA_ARCHS" | tr ';,' '  ' | awk '{print $NF}'); \
    cmake -G Ninja -S strata/engine -B /build -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_CUDA=ON -DSTRATA_BUILD_TESTS=OFF \
        -DSTRATA_BUILD_HY4=OFF -DSTRATA_BUILD_INKLING=ON -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_PORTABLE=ON -DSTRATA_Q6K_EXPERTS=ON \
        "-DCMAKE_CUDA_ARCHITECTURES=${real};${last}-virtual"; \
    cmake --build /build --target strata-inkling -j "$(nproc)"; \
    bin=""; for c in /build/src/inkling2/strata-inkling /build/strata-inkling; do [ -f "$c" ] && bin="$c"; done; \
    [ -n "$bin" ] || { echo "strata-inkling was not built"; exit 1; }; \
    mkdir -p /out && cp "$bin" /out/strata-inkling && strip --strip-unneeded /out/strata-inkling && ls -l /out; \
    echo "$CUDA_ARCHS" > /out/ARCHS

# ---- 2. the official image with the local engine package in place of the shipped one ---------------------------------
FROM ${STRATA_IMAGE}
ARG ENGINE_VERSION=0.1.70
ARG BUILD_TAG=vramtune1
COPY --from=build /out/ /tmp/ink-build/
COPY --from=build /src/strata/tools/packaging/package_engine.py /src/strata/tools/packaging/binary_deps.py /opt/strata/tools/packaging/
RUN set -e; \
    py=/opt/strata/terminal/python/bin/python3; \
    pkgs=/opt/strata/components/shapes/inkling2/engine; \
    shipped=$(ls -d "$pkgs"/*/ | head -1); \
    stage=/tmp/ink-stage; mkdir -p "$stage"; \
    # the CUDA libraries, licence notices and the system-library list of the shipped package are reused as they are
    cp -a "$shipped"/lib*.so* "$shipped"/SYSTEM-LIBS.txt "$stage"/; cp -a "$shipped"/licenses "$stage"/; \
    cp /tmp/ink-build/strata-inkling "$stage"/strata-inkling; chmod 0755 "$stage"/strata-inkling; \
    archs_raw=$(cat /tmp/ink-build/ARCHS); \
    printf '{"version": "%s", "shape": "inkling2", "source": "inkling-deploy-rtx-3060-12GB engine/Dockerfile", "commit": "v0.2.23+%s", "archs": "%s", "cuda": "13.0", "portable": true}\n' \
        "$ENGINE_VERSION" "$BUILD_TAG" "$archs_raw" > "$stage"/BUILD.json; \
    LD_LIBRARY_PATH="$stage" "$stage"/strata-inkling --version; \
    rm -rf "$shipped"; \
    archs=""; for a in $(echo "$archs_raw" | tr ';,' '  '); do archs="$archs --arch sm_$a"; done; \
    last=$(echo "$archs_raw" | tr ';,' '  ' | awk '{print $NF}'); \
    "$py" /opt/strata/tools/packaging/package_engine.py --src "$stage" --backend cuda --shape inkling2 --version "$ENGINE_VERSION" \
        --out "$pkgs" $archs --arch "compute_$last" --min-driver nvidia=580.65 --variant cuda13 --platform linux-x86_64 \
        --build-id "local-${ENGINE_VERSION}-${BUILD_TAG}-cuda13.0" --include SYSTEM-LIBS.txt --include 'licenses/*'; \
    for d in "$pkgs"/*/; do "$py" /opt/strata/tools/packaging/package_engine.py --verify "$d"; done; \
    rm -rf /tmp/ink-build "$stage"; ls -l "$pkgs"/*/
LABEL org.opencontainers.image.title="Strata + patched strata-inkling (VRAM reserve overrides)" \
      com.inkling-deploy.engine-build="local-${ENGINE_VERSION}-${BUILD_TAG}"
