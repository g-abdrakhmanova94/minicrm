"""Restore the bundled teaching dataset to a new PostgreSQL database."""
from pathlib import Path
import subprocess
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
BACKUP = ROOT / 'docs/evidence/minicrm_20261204_141615_1800.dump'
EXPECTED_COUNTS = 'clients|9\nevents|11\ntickets|8'
COUNTS_SQL = """
SELECT 'clients', count(*) FROM clients
UNION ALL SELECT 'events', count(*) FROM ticket_events
UNION ALL SELECT 'tickets', count(*) FROM tickets
ORDER BY 1
"""


def postgres(command, *args, **kwargs):
    return subprocess.run(
        ['docker', 'compose', 'exec', '-T', 'db', 'sh', '-c',
         f'exec {command} -U "$POSTGRES_USER" "$@"', 'sh', *args],
        cwd=ROOT, check=True, **kwargs,
    )


def main():
    if not BACKUP.is_file():
        raise SystemExit(f'Bundled backup is missing: {BACKUP}')
    name = 'minicrm_demo_restore_' + uuid4().hex[:12]
    postgres('createdb', name)
    try:
        with BACKUP.open('rb') as dump:
            postgres('pg_restore', '--exit-on-error', '-d', name, stdin=dump)
        counts = postgres(
            'psql', '-X', '-v', 'ON_ERROR_STOP=1', '-At', '-d', name, '-c', COUNTS_SQL,
            stdout=subprocess.PIPE, text=True,
        ).stdout.strip()
        if counts != EXPECTED_COUNTS:
            raise RuntimeError(f'Unexpected counts in {name}: {counts}')
    except (subprocess.CalledProcessError, RuntimeError):
        print(f'Restore failed. Database {name} is separate from the application database.', flush=True)
        raise

    print(f'PASS: restored {BACKUP.name} into {name}\n{counts}')


if __name__ == '__main__':
    main()
