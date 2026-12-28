#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKUP_PATH="${1:-}"
cd "$ROOT_DIR"
if [[ -z "$BACKUP_PATH" || ! -f "$BACKUP_PATH" ]]; then
  echo "Usage: deploy/scripts/restore-postgres.sh backups/<verified-backup>.dump" >&2
  exit 2
fi
if [[ "${RESTORE_CONFIRMATION:-}" != "RESTORE_TO_EMPTY_DATABASE" ]]; then
  echo "Set RESTORE_CONFIRMATION=RESTORE_TO_EMPTY_DATABASE after verifying the target is an empty recovery database." >&2
  exit 1
fi
set -a
source ./.env.production
set +a
docker compose --env-file .env.production -f docker-compose.production.yml --profile tools run --rm --entrypoint pg_restore db-tools \
  --host "$PGHOST" --port "$PGPORT" --username "$PGUSER" --dbname "$PGDATABASE" \
  --exit-on-error --no-owner "/backups/$(basename "$BACKUP_PATH")"
