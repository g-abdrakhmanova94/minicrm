#!/usr/bin/env bash
set -euo pipefail
# Only on a local, disposable educational dataset.
# 1. Create client + ticket through UI. 2. Set test fault injection:
# Edit .env: ENABLE_TEST_FAULT=1 and TEST_FAULT_CLOSE=1
# docker compose up -d --force-recreate backend
# 3. Close ticket: API must return 503; SQL should show open status and 0 closed events.
# 4. Reset TEST_FAULT_CLOSE=0 and recreate backend. Repeat close: closed + exactly 1 event.
TICKET_ID=${1:?Usage: scripts/demo_fault.sh TICKET_ID}
[[ $TICKET_ID =~ ^[0-9]+$ ]] || { echo "TICKET_ID must be numeric" >&2; exit 2; }
USER=${POSTGRES_USER:-minicrm}; DB=${POSTGRES_DB:-minicrm}
docker compose exec -T db psql -U "$USER" -d "$DB" -c "SELECT id,status,closed_at FROM tickets WHERE id=$TICKET_ID;"
docker compose exec -T db psql -U "$USER" -d "$DB" -c "SELECT event_type,count(*) FROM ticket_events WHERE ticket_id=$TICKET_ID GROUP BY event_type;"
