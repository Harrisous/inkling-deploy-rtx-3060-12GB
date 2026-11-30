#!/bin/sh
# Run inside llamacpp-build:cuda13 with the fork checked out at /src.
# -rpath-link: libggml-cuda.so needs the driver library libcuda.so.1 (the branch calls cuMem* for its memory pool);
# the devel image only has it under compat/, where the linker does not look when it links llama-server.
set -e
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF \
      -DCMAKE_EXE_LINKER_FLAGS=-Wl,-rpath-link,/usr/local/cuda/compat
cmake --build build -j 14 --target llama-server llama-bench
