#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TAG="${1:-}"
if [[ -z "$TAG" ]]; then
  echo "Usage: deploy/scripts/deploy.sh <immutable-image-tag>" >&2
  exit 2
fi
cd "$ROOT_DIR"
if [[ ! -f .env.production ]]; then
  echo "Missing .env.production. Copy PRODUCTION_ENV.example and configure it on the server." >&2
  exit 1
fi

set -a
source ./.env.production
set +a
LOCAL_ADMIN_MODE_VALUE="${LOCAL_ADMIN_MODE:-false}"
if [[ "${LOCAL_ADMIN_MODE_VALUE,,}" != "false" || "${APP_ENV:-}" != "production" || "${DATA_BACKEND:-}" != "postgres" ]]; then
  echo "Refusing deployment: production mode, PostgreSQL, and LOCAL_ADMIN_MODE=false are required." >&2
  exit 1
fi

export IMAGE_TAG="$TAG"
COMPOSE=(docker compose --env-file .env.production -f docker-compose.production.yml)
"${COMPOSE[@]}" build backend frontend
"${COMPOSE[@]}" run --rm backend alembic upgrade head
"${COMPOSE[@]}" up -d --remove-orphans
"${COMPOSE[@]}" ps
