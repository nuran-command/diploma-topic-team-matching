# PostgreSQL backup and restore

Run the commands from the repository root with Python 3 and a running Compose `db` service. The script uses the PostgreSQL tools in that container, so it uses the same client major version as the server. Use the same Compose project and environment file as the database you intend to back up.

```bash
mkdir -p "$HOME/diploma-backups"
python3 backend/scripts/postgres_backup.py backup "$HOME/diploma-backups/diploma-2026-12-24.pgdump"
python3 backend/scripts/postgres_backup.py restore "$HOME/diploma-backups/diploma-2026-12-24.pgdump" diploma_restore_test
```

For a named stack, pass `--project-name <name>` and, if applicable, `--env-file <path>` before `backup` or `restore`. The backup takes a consistent snapshot of the database configured as `POSTGRES_DB`. It writes a PostgreSQL custom archive with file permissions restricted to the current user. The requested archive name is published only after the dump succeeds. Choose a new path for each backup.

Restore checks that PostgreSQL can read the archive catalog, then creates a new database with a name ending in `_test`. Choose a fresh name for each rehearsal. An existing database causes the command to fail before loading the archive. Schema and data restore in one transaction. If loading fails, the new database stays empty and can be inspected or removed separately. The restore keeps the archive's schema and rows and uses the destination role's ownership and privileges.

Use archives from a trusted PostgreSQL source. Store copies outside the repository with restricted access because they contain account and application data. A database dump covers one database. Store deployment configuration and cluster-level roles separately. [PostgreSQL pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html) and [pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html).

## Verify a restored copy

On a disposable seeded stack, run the query below against the restored database. Compare the results with the source at backup time. Prefix the command with the same Compose project and environment options when using a named stack.

```bash
docker compose exec -T db sh -c 'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1"' sh diploma_restore_test <<'SQL'
SELECT version_num FROM alembic_version;
SELECT
  (SELECT count(*) FROM users) AS users,
  (SELECT count(*) FROM teams) AS teams,
  (SELECT count(*) FROM topics) AS topics,
  (SELECT count(*) FROM applications) AS applications,
  (SELECT count(*) FROM applications WHERE submission_snapshot IS NOT NULL) AS snapshots;
SQL
```

Point a disposable backend at the restored database and run `alembic check` to check it against the models. For a seeded restore, sign in with a demo account and read the restored applications to verify that the API can use the recovered state.

## Restore rehearsal

The Docker rehearsal restored migration `0010` to `diploma_restore_test`. Rows in all 17 public tables and the sequence values matched the source. The restored database held 14 users, 6 topics, 2 teams, and 1 pending application with a submission snapshot. Alembic reported no new upgrade operations. The restored API accepted a demo supervisor login, returned the saved application and snapshot, and passed the existing `app.demo_check` workflow.

An existing backup file and the source database both survived attempted reuse. An unreadable archive was rejected before database creation. A truncated archive failed during load and left the new database without application tables. A failed dump published no archive.
