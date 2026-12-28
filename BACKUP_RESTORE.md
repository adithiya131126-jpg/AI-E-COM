# STREETLANE backup and restore

Render PostgreSQL + Netlify frontend. Backups are taken at the database provider; this repository never automates a production restore and never overwrites production data automatically.

## Backups

### Render PostgreSQL (recommended)
Enable provider-managed automated backups and point-in-time recovery in the Render dashboard before accepting real data. Keep a retention window appropriate for the workload.

### Manual backup (workstation with PostgreSQL client tools)
Do not include the password in command text. Set connection values from an approved password manager/provider console:

```powershell
New-Item -ItemType Directory -Path .\backups -Force | Out-Null
$backupFile = '.\backups\streetlane-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.dump'
pg_dump --format=custom --no-owner --file $backupFile --host $env:PGHOST --port $env:PGPORT --username $env:PGUSER --dbname $env:PGDATABASE
if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed; do not use this backup.' }
```

Store the backup file outside Git (`.env`, secrets, database backups, and logs are ignored by Git).

## Restore

Restore only into a staging or fresh target database, never directly over production without an explicit, approved change:

```powershell
pg_restore --format=custom --no-owner --clean --if-exists --host $env:PGHOST --port $env:PGPORT --username $env:PGUSER --dbname $env:PGDATABASE --file $backupFile
```

After restore, run `alembic upgrade head` against the target and verify schema/table counts before pointing the API at it.

## Do not overwrite production data

- `backend/migrate_json_to_postgres.py` stops if a target collection already has rows; it does not remove or alter source JSON.
- Run JSON imports only against a separate, empty staging database and reconcile counts first.
- Render pre-deploy runs `alembic upgrade head` only; there is no destructive automatic downgrade.

## Rollback

Use Render deploy history to roll back the API and Netlify site together. Database schema changes must remain backward-compatible with the previous app version.