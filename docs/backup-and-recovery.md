# Backup and recovery

The current supported online backup path is SQLite. The CLI uses SQLite's backup API, runs `PRAGMA integrity_check`, refuses to overwrite an existing backup or restore destination, and restores only to a new file. No automatic backup schedule or off-site replication is configured.

## Create and verify

```powershell
uv run python -m backend.database.backup create
uv run python -m backend.database.backup verify data/backups/<archivo>.db
```

Keep backups outside the application volume as well as in the ignored local backup directory when a real recovery objective requires protection from disk/host loss. Restrict access because the database may include station history and Jev remote-call audit metadata. Retention and migration changes should always be preceded by a fresh backup.

## Restore to a new database file

```powershell
uv run python -m backend.database.backup restore data/backups/<archivo>.db --destination data/restore/siata_intelligence.db
uv run python -m backend.database.backup verify data/restore/siata_intelligence.db
```

The CLI will not replace an existing destination. Review the restored schema and records before changing `DATABASE_URL` to point at it. Preserve the original database and backup until the restored deployment has been separately reviewed.

## Schema migration recovery

For a new database, run `uv run alembic upgrade head`. For an existing database, compare its schema with the migration history first; create and verify a backup before any migration. `alembic stamp` changes migration bookkeeping and must be used only after a manual schema comparison proves the live schema matches the selected revision. Do not use it to silence a migration error.

If a migration fails, stop the migration process, preserve the original DB and logs, and restore the verified backup to a new path for diagnosis. SQLite is the only engine supported by this online backup utility; other engines need their native backup and restore tools.
