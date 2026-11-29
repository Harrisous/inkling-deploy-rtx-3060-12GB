#!/usr/bin/env bash
# Create .env from .env.example: fills in your uid/gid and an API key.
#
#   ./scripts/init-env.sh              # first time: makes .env with a fresh random key
#   ./scripts/init-env.sh --force      # write .env again from .env.example, keeping the key you already have
#   ./scripts/init-env.sh --new-key    # write .env again with a new key
set -euo pipefail

cd "$(dirname "$0")/.."

mode="${1:-}"
if [[ -f .env && "$mode" != "--force" && "$mode" != "--new-key" ]]; then
  echo ".env already exists; keeping it (--force rewrites it and keeps the key, --new-key also makes a new key)."
  exit 0
fi

key=""
if [[ -f .env && "$mode" == "--force" ]]; then
  key=$(sed -n 's/^API_KEY=//p' .env | head -1)
fi
if [[ -z "$key" ]]; then
  command -v openssl >/dev/null 2>&1 || { echo "openssl is needed to make the API key." >&2; exit 1; }
  key=$(openssl rand -hex 24)
  made="a new API key"
else
  made="the API key you already had"
fi

umask 077
sed -e "s/^HOST_UID=.*/HOST_UID=$(id -u)/" \
    -e "s/^HOST_GID=.*/HOST_GID=$(id -g)/" \
    -e "s/^API_KEY=.*/API_KEY=${key}/" \
    .env.example > .env.tmp
mv .env.tmp .env

mkdir -p data
echo "Wrote .env with ${made} and uid/gid $(id -u):$(id -g)."
echo "Next: docker compose up -d && docker compose logs -f"
