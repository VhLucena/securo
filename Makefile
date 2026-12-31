.PHONY: recreate-db

recreate-db:
	@set -eu; \
	backup="$$(git ls-tree -r --name-only origin/home-lab backups/database/ | sort | tail -n 1)"; \
	test -n "$$backup" || { echo "No database backup found on origin/home-lab."; exit 1; }; \
	echo "This will permanently replace the local database with: $$backup"; \
	printf "Type RECREATE to continue: "; \
	read confirmation; \
	test "$$confirmation" = "RECREATE" || { echo "Cancelled."; exit 1; }; \
	docker compose stop backend celery-worker celery-beat; \
	docker compose exec -T db psql -U postgres -d postgres -v ON_ERROR_STOP=1 \
		-c "DROP DATABASE IF EXISTS securo WITH (FORCE);" \
		-c "CREATE DATABASE securo;"; \
	git show "origin/home-lab:$$backup" | gzip -dc \
		| docker compose exec -T db psql -U postgres -d securo -v ON_ERROR_STOP=1; \
	docker compose up -d; \
	docker compose ps
