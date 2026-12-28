#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"
if [[ ! -f .env.production ]]; then
  echo "Missing .env.production." >&2
  exit 1
fi
set -a
source ./.env.production
set +a
for key in PGHOST PGPORT PGDATABASE PGUSER PGPASSWORD; do
  if [[ -z "${!key:-}" ]]; then
    echo "Missing required PostgreSQL variable: $key" >&2
    exit 1
  fi
done

mkdir -p backups
BACKUP_NAME="streetlane-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose --env-file .env.production -f docker-compose.production.yml --profile tools run --rm db-tools \
  --host "$PGHOST" --port "$PGPORT" --username "$PGUSER" --dbname "$PGDATABASE" \
  --format=custom --no-owner --file "/backups/$BACKUP_NAME"
sha256sum "backups/$BACKUP_NAME" > "backups/$BACKUP_NAME.sha256"
echo "Database backup created: backups/$BACKUP_NAME"
