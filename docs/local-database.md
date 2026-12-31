# Local database refresh

The local environment uses the code checked out in this repository and a
database copied from the home lab when needed. The home lab is the production
environment for this setup and runs the `home-lab` branch.

## Recreate the local database from the latest backup

From the repository root:

```bash
cd /Users/vini/personal/securo
git switch home-lab
git fetch origin home-lab
make recreate-db
```

The command finds the newest committed file under
`backups/database/` on `origin/home-lab`, asks for an explicit confirmation,
drops and recreates only the local PostgreSQL database named `securo`, imports
the dump, and starts the application again.

The confirmation is intentionally required because this operation permanently
replaces the local database. It does not delete Docker volumes, attachments, or
the repository checkout.

## What this does not copy

The database dump contains Securo's structured data: accounts, transactions,
categories, rules, assets, and settings. Files stored outside PostgreSQL, such
as uploaded attachments, are not included in the database dump.
