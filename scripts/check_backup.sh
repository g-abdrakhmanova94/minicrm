#!/usr/bin/env bash
set -euo pipefail
# Execute from project root after docker compose up -d --build
# Separate destination DB, never overwrite live data.
mkdir -p docs/evidence
STAMP=$(date +%Y%m%d_%H%M%S)_$$
RESTORE_DB="minicrm_restore_$STAMP"
BACKUP="docs/evidence/minicrm_${STAMP}.dump"
DB_USER=$(docker compose exec -T db printenv POSTGRES_USER)
DB_NAME=$(docker compose exec -T db printenv POSTGRES_DB)
echo '[1/4] Source counts and row digests'
docker compose exec -T db psql -U "$DB_USER" -d "$DB_NAME" -Atc "SELECT 'clients',count(*),md5(coalesce(string_agg(to_jsonb(c)::text, ',' ORDER BY id), '')) FROM clients c UNION ALL SELECT 'tickets',count(*),md5(coalesce(string_agg(to_jsonb(t)::text, ',' ORDER BY id), '')) FROM tickets t UNION ALL SELECT 'events',count(*),md5(coalesce(string_agg(to_jsonb(e)::text, ',' ORDER BY id), '')) FROM ticket_events e ORDER BY 1" > docs/evidence/source_counts.txt
cat docs/evidence/source_counts.txt
echo '[2/4] Create PostgreSQL custom-format backup'
docker compose exec -T db pg_dump -Fc -U "$DB_USER" "$DB_NAME" > "$BACKUP"
test -s "$BACKUP"
echo "[3/4] Restore to separate database $RESTORE_DB"
docker compose exec -T db createdb -U "$DB_USER" "$RESTORE_DB"
cat "$BACKUP" | docker compose exec -T db pg_restore --exit-on-error -U "$DB_USER" -d "$RESTORE_DB"
echo '[4/4] Verify restored counts and row digests'
docker compose exec -T db psql -U "$DB_USER" -d "$RESTORE_DB" -Atc "SELECT 'clients',count(*),md5(coalesce(string_agg(to_jsonb(c)::text, ',' ORDER BY id), '')) FROM clients c UNION ALL SELECT 'tickets',count(*),md5(coalesce(string_agg(to_jsonb(t)::text, ',' ORDER BY id), '')) FROM tickets t UNION ALL SELECT 'events',count(*),md5(coalesce(string_agg(to_jsonb(e)::text, ',' ORDER BY id), '')) FROM ticket_events e ORDER BY 1" > docs/evidence/restore_counts.txt
cat docs/evidence/restore_counts.txt
diff -u docs/evidence/source_counts.txt docs/evidence/restore_counts.txt
# Read the restored database with the *application's* SQLAlchemy models.
docker compose exec -T -e RESTORE_DB="$RESTORE_DB" backend python -c 'import os; from app.db import DATABASE_URL; from app.models import Client,Ticket,TicketEvent; from sqlalchemy import create_engine,select,func; from sqlalchemy.engine import make_url; from sqlalchemy.orm import Session; e=create_engine(make_url(DATABASE_URL).set(database=os.environ["RESTORE_DB"])); s=Session(e); counts=(s.scalar(select(func.count()).select_from(Client)),s.scalar(select(func.count()).select_from(Ticket)),s.scalar(select(func.count()).select_from(TicketEvent))); print("PASS: app ORM connected to restored database, counts:",counts); s.close(); e.dispose()' | tee docs/evidence/app_orm_restore.txt
printf 'PASS: PostgreSQL restore verified; backup %s; restored database %s\n' "$BACKUP" "$RESTORE_DB" | tee docs/evidence/backup_result.txt
