#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TAG="${1:-}"
if [[ -z "$TAG" ]]; then
  echo "Usage: deploy/scripts/rollback.sh <previous-image-tag>" >&2
  exit 2
fi
cd "$ROOT_DIR"
export IMAGE_TAG="$TAG"
docker compose --env-file .env.production -f docker-compose.production.yml up -d --no-build --remove-orphans
docker compose --env-file .env.production -f docker-compose.production.yml ps
echo "Application image rolled back to $TAG. Database migrations are forward-only; restore a verified backup only through the separate restore procedure."
