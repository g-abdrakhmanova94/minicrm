# Доказательства проверок MiniCRM

- [Восемь тестов pytest](pytest_output.txt).
- [Миграция 001 → head, перезапуск, ограничения, управляемый откат](postgres_integration.txt).
- [Два параллельных закрытия и повтор](parallel_postgres.txt).
- [План PostgreSQL](index_explain.txt).
- [Резервная копия и восстановление](backup_result.txt), [сверка источника](source_counts.txt) и [копии](restore_counts.txt), [проверка ORM](app_orm_restore.txt), [чтение восстановленной базы через FastAPI](restored_api.txt).
- [Основной браузерный сценарий](browser_check.txt) и [загрузка, клавиатура и архив клиентов](browser_states.txt).
- [Снимки до и после](../interface-polish-report.md#снимки).

Резервная копия PostgreSQL [minicrm_20261204_141615_1800.dump](minicrm_20261204_141615_1800.dump) лежит рядом с доказательствами. Чтобы проверить именно эту копию, запустите приложение и выполните `python scripts/restore_demo_backup.py` из корня проекта. Его имя записано в `backup_result.txt`. В репозиторий включён только этот учебный дамп. Новые копии игнорируются Git.
