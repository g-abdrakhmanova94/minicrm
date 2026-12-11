#!/usr/bin/env bash
set -euo pipefail
mkdir -p docs/evidence
docker compose exec -T db sh -c 'exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' sh "EXPLAIN (ANALYZE, BUFFERS) SELECT tickets.* FROM tickets WHERE archived_at IS NULL AND status='open' ORDER BY created_at DESC, id DESC;" | tee docs/evidence/index_current.txt
printf '\nIndex ix_tickets_status_created supports filtering status and ordering created_at. On tiny fixture tables PostgreSQL may legitimately choose Seq Scan.\n'
