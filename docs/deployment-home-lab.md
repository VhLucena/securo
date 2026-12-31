# Home lab deployment

The Proxmox VM runs the Securo checkout at `/home/vini/securo` on the `home-lab`
branch. The VM is reached over Tailscale at `100.96.162.116`.

## Manual deploy

Use this when the automatic deploy is unavailable or when you want to deploy
explicitly:

```bash
ssh vini@100.96.162.116
cd /home/vini/securo
git switch home-lab
git pull --ff-only origin home-lab
docker compose up -d --build
docker compose ps
```

If the checkout does not exist yet:

```bash
ssh vini@100.96.162.116
git clone https://github.com/VhLucena/securo.git /home/vini/securo
cd /home/vini/securo
git switch --track origin/home-lab
docker compose up -d --build
```

The compose stack runs database migrations before starting the backend. A
failed migration prevents the application containers from serving a partially
migrated database.

## Automatic deploy

The workflow `.github/workflows/deploy-home-lab.yml` runs after a push to
`home-lab` (including a merge into that branch). It uses a GitHub Actions
self-hosted runner installed in the VM with the labels `Linux` and `home-lab`.

The runner must run as user `vini`, have access to `/home/vini/securo`, and be
allowed to run Docker commands. The one-time setup is done in the repository's
GitHub settings under **Settings → Actions → Runners → New self-hosted runner**;
GitHub supplies the registration token and the exact runner download command.

After registration, verify that the runner is online and has the `home-lab`
label. The workflow can also be started manually from the **Actions** tab using
`Run workflow`.

The workflow intentionally uses `git pull --ff-only` and does not overwrite
local files. If the VM checkout has uncommitted changes, the deploy fails
safely and requires manual cleanup.
