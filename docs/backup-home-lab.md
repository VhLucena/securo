# Home lab database backups

Securo runs PostgreSQL in the `db` Docker Compose service. The backup workflow
creates a compressed SQL dump once a day from the home lab VM and commits it to
the private `home-lab` branch under `backups/database/`.

The workflow is intentionally stored on the repository default branch because
GitHub scheduled workflows run from the default branch. It still runs on the
self-hosted `home-lab` runner and always reads the deployed checkout at
`/home/vini/securo`.

## Automatic backup

The scheduled run starts at 03:15 in São Paulo. It can also be started manually
from the GitHub Actions page with **Run workflow**.

Each backup is named with its creation time, for example:

```text
backups/database/securo-2026-12-31-031500.sql.gz
```

The backup commit uses `[skip ci]` so a backup does not trigger the application
deployment workflow.

## Restore manually

Copy the desired `.sql.gz` file to the home lab VM, then restore it into the
PostgreSQL container after stopping the application services that use the
database:

```bash
cd /home/vini/securo
docker compose stop backend celery-worker celery-beat
gzip -dc backups/database/securo-YYYY-MM-DD-HHMMSS.sql.gz \
  | docker compose exec -T db psql -U postgres -d securo
docker compose up -d
```

Restoring a dump replaces data in the target database. Confirm the selected
backup and database before running the restore.
