#!/bin/sh
for i in $(seq 100); do sleep 3; curl -sf http://127.0.0.1:${1:-8091}/health >/dev/null && { echo up; exit 0; }; docker ps -q -f name=llamacpp-bench | grep -q . || { echo "container exited"; docker logs llamacpp-bench 2>&1 | tail -25 | cut -c1-250; exit 1; }; done; echo timeout; exit 1
