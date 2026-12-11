# MiniCRM

Итоговый проект по курсу «Вайбкодинг». Гульнара Абдрахманова.

[Чек-лист оценки со ссылками на код и результаты](#чек-лист-оценки-проекта) · [Быстрый запуск](#1-быстрый-запуск)

MiniCRM помогает небольшой команде вести обращения клиентов. В приложении можно добавить клиента, зарегистрировать обращение, обновить его статус и посмотреть историю. Закрытые обращения можно перенести в архив.

## 1. Быстрый запуск

Требуется **Docker Desktop с включённым Docker Compose v2** и свободный порт 8080.

1. Выполните `git clone https://github.com/g-abdrakhmanova94/minicrm.git` и перейдите в каталог командой `cd minicrm`.
2. Создайте `.env` из `.env.example`:
   - PowerShell: `Copy-Item .env.example .env`
   - Bash: `cp .env.example .env`
3. В `.env` замените `REPLACE_WITH_LONG_RANDOM_PASSWORD` на свой длинный **случайный пароль из букв и цифр** (не коммитьте `.env`).
4. Выполните: `docker compose up --build -d --wait`
5. Откройте **http://localhost:8080**. Для проверки API откройте [health](http://localhost:8080/api/health).
6. Создайте клиента, затем обращение, измените его, закройте и откройте историю. Данные сохранятся в volume `pgdata` при перезапуске.

Если сборка frontend требует загрузить npm-пакеты, необходим интернет-доступ в момент сборки. На чистом ПК `docker compose up --build -d --wait` автоматически устанавливает зависимости внутри контейнера.

Остановка без потери БД: `docker compose down`; запуск повторно: `docker compose up -d`. **Не выполняйте `docker compose down -v`**, если данные нужны: `-v` удаляет том с БД.

Посмотреть состояние: `docker compose ps`; логи: `docker compose logs --tail=100 backend`. Проверить API через браузер: `http://localhost:8080/api/health`.

## 2. Пользователь и основной сценарий

Сотрудник команды добавляет клиента и регистрирует его обращение. Пока обращение в работе, можно изменить его описание, статус или приоритет. При закрытии в истории появляется запись. Перенос в архив убирает обращение из рабочего списка и сохраняет его историю.

MiniCRM запускается локально на `127.0.0.1` как общая учебная доска с вымышленными данными. Для работы на доске вход в аккаунт не нужен.

## 3. Архитектура

- `frontend/`: React + TypeScript + Vite, интерфейс с таблицами, поиском, фильтрами и карточками.
- `backend/app/`: FastAPI + SQLAlchemy 2 + Pydantic, валидация API, управление транзакциями.
- `backend/alembic/`: миграции `001` (исходная БД) и `002` (добавление `tickets.priority` с `normal` по умолчанию и индекса).
- `db`: PostgreSQL 16, volume `pgdata` с сохранением после перезапуска.
- `frontend/nginx.conf`: reverse proxy `/api` → backend. Нет публичного backend-порта.
- `scripts/`: проверка backup/restore, EXPLAIN, конкурентной записи и вывод состояния БД.
- `backend/tests/`: 8 обязательных тестов, локально используют изолированные SQLite файлы. **SQLite — только для быстрых тестов; целевая БД — PostgreSQL.**

### Таблицы и ограничения

```text
clients (id PK, name NOT NULL CHECK length 1..120, email UNIQUE NOT NULL,
         company, archived_at, created_at)
    1 ───── N tickets (id PK, client_id FK RESTRICT, title NOT NULL CHECK length 1..160,
                      description NOT NULL, status CHECK open|in_progress|closed,
                      priority CHECK low|normal|high, archived_at, closed_at, created_at)
                 1 ───── N ticket_events (id PK, ticket_id FK RESTRICT,
                             event_type CHECK created|closed,
                             UNIQUE(ticket_id,event_type), created_at)
```

Технические гарантии: `FK`, `UNIQUE`, `NOT NULL`, `CHECK` действуют даже при прямых SQL-запросах. ORM не заменяет ограничения на уровне БД. Все SQL в приложении параметризованы средствами SQLAlchemy. Поля не содержат HTML-разметки; React выводит строки как текст (без `dangerouslySetInnerHTML`).

### Индекс и частый запрос

Частый запрос: «показать активные открытые обращения, новые сверху».

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT tickets.* FROM tickets
WHERE archived_at IS NULL AND status = 'open'
ORDER BY created_at DESC, id DESC;
```

`ix_tickets_status_created(status,created_at)` соответствует фильтрации и сортировке. PostgreSQL **вправе выбрать Seq Scan** при малом количестве данных: это не свидетельствует о дефекте индекса. Запустить: `bash scripts/check_index.sh`. Результат сохраняется в `docs/evidence/index_current.txt` после запуска. План от 4 декабря сохранён отдельно в `docs/evidence/index_explain.txt`.

## 4. Транзакция и правила корректности

Инвариант: **на одно обращение может существовать не более одного события `closed`**.

1. `UPDATE tickets ... WHERE status != 'closed' AND archived_at IS NULL` выполняется атомарно.
2. Если обновлена 1 строка, добавляется `INSERT ticket_events(event_type='closed')`.
3. Оба изменения фиксируются одним `COMMIT`; при ошибке — один `ROLLBACK`.
4. При повторе UPDATE меняет 0 строк, событие повторно не создаётся.
5. При двух параллельных запросах PostgreSQL блокирует строку при UPDATE, а `UNIQUE(ticket_id,event_type)` обеспечивает дополнительную защиту.

### Демонстрация управляемого сбоя

Все шаги выполняются на учебных данных.

1. Через UI создайте обращение, запомните ID.
2. В `.env` установите `ENABLE_TEST_FAULT=1`, `TEST_FAULT_CLOSE=1`, примените `docker compose up -d --force-recreate backend`.
3. Нажмите «Закрыть» — получите HTTP 503, запись остаётся открытой, сообщение об успехе **не появляется**.
4. Выполните `bash scripts/demo_fault.sh ID` в Bash (Windows: WSL/Git Bash). SQL покажет `open` и отсутствие события `closed`.
5. Установите `TEST_FAULT_CLOSE=0`, снова пересоздайте backend; повторно закройте заявку — `closed`, ровно одно событие.
6. Возвратите `ENABLE_TEST_FAULT=0`; убедитесь, что контролируемый сбой отключён.

Проверка параллелизма на **реальном PostgreSQL**: после запуска Docker приложения выполните `python scripts/check_parallel_postgres.py` (нужен Python 3); скрипт создаёт синтетические данные и отправляет два одновременных запроса + повтор.

## 5. Миграция со старыми данными

Для демонстрации не использовать существующую продовую БД: создайте отдельную учебную БД или SQLite-файл.

Автоматизированный тест `test_07_migrate_preserve_old_data` выполняет:
1. `alembic upgrade 001` на новой отдельной БД;
2. `INSERT` вымышленных старого клиента и обращения;
3. `alembic upgrade head` (ревизия `002`);
4. `SELECT` и проверку старого `id`, `client_id`, `title`, количества записей и значения нового поля `priority='normal'`.

Для проверки на PostgreSQL в отдельной базе используйте те же команды с `DATABASE_URL` этой отдельной БД. Основной backend при запуске автоматически обновляет схему до `head`.

## 6. Резервное копирование и восстановление

Для проверки **приложенного учебного дампа** запустите Docker Compose и выполните `python scripts/restore_demo_backup.py` из корня проекта. Скрипт работает из PowerShell и Bash, восстанавливает дамп в новую PostgreSQL и сверяет 9 клиентов, 8 обращений и 11 событий. Текущая БД приложения при этом не используется как цель восстановления.

**После запуска Docker и создания тестовой заявки** выполните в Bash/WSL/Git Bash из корня проекта:

```bash
bash scripts/check_backup.sh
```

Скрипт:
- получает количество записей в трёх таблицах источника;
- создаёт `pg_dump -Fc` в `docs/evidence/`;
- создаёт отдельную БД `minicrm_restore_<дата>_<процесс>` и восстанавливает копию через `pg_restore`;
- сравнивает количества записей и контрольные суммы строк и сохраняет подтверждение в `docs/evidence/backup_result.txt`;
- проверяет, что восстановленный набор таблиц читается приложением через SQLAlchemy в отдельном backend-контейнере (см. скрипт).

Выполненный прогон PostgreSQL описан в [backup_result.txt](docs/evidence/backup_result.txt). Отдельный экземпляр FastAPI прочитал восстановленные таблицы. [Проверка API](docs/evidence/restored_api.txt)

## 7. Тесты

Интеграционный прогон на локальной учебной базе запускается из корня проекта командой `python scripts/check_postgres.py`. Скрипт проверяет миграцию в отдельной БД, сохранность после перезапуска, ограничения PostgreSQL и управляемый откат. Он добавляет вымышленные записи и перезапускает backend.

Для проверки клиентского кода выполните `npm ci` и `npm run build` в каталоге `frontend`. Сборка включает строгую проверку TypeScript.

Python 3.12+ (для быстрого локального тестирования без Docker):

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -v | tee ../docs/evidence/pytest_output.txt
```

На Windows PowerShell без `tee`: `python -m pytest -v *> ..\docs\evidence\pytest_output.txt`.

- 01 CRUD + проверка БД
- 02 Невалидные и граничные данные, несуществующий FK
- 03 Сохранность после перевода соединения БД на новое соединение (полный рестарт контейнера нужно отдельно показать на PostgreSQL)
- 04 Управляемый rollback, затем успешный повтор
- 05 Повтор и два параллельных запроса (SQLite smoke test + отдельная PostgreSQL интеграционная проверка)
- 06 Границы общей учебной доски (никаких персональных или закрытых функций)
- 07 Миграция 001→002 со старыми записями
- 08 Изолированное восстановление SQLite для локального smoke test + **обязательный** отдельный `pg_dump/pg_restore` для PostgreSQL

Ожидаемые и фактические результаты SQLite, PostgreSQL и Chrome приведены в [отчёте проверок](docs/TEST_REPORT.md).

## 8. Проверка ошибок UI

1. Создайте клиента и откройте форму нового обращения.
2. Остановите backend: `docker compose stop backend`.
3. Заполните форму и нажмите «Сохранить».
4. Убедитесь: сообщение об успехе не показывается, ошибка видна, поля формы **остаются заполненными**.
5. Восстановите backend: `docker compose start backend`, повторите сохранение.

## 9. Работа с AI и материалы на защиту

[Два промпта и разбор изменения](docs/AI_PROMPTS.md), [сценарий защиты](docs/DEFENSE.md) и [чек-лист оценки](#чек-лист-оценки-проекта).

## 10. Известные ограничения

- Архивные записи можно просматривать. Возврат записей из архива и отправка почты не реализованы.

## 11. Первичные вымышленные данные и Git

Чтобы быстро заполнить UI после первого запуска, выполните: `python scripts/seed_demo.py`. Скрипт использует только вымышленные имена и зарезервированный примерный домен `example.org` (никаких реальных сообщений не отправляется). Для чистого тестирования оставьте пустую базу.

[GitHub Actions](https://github.com/g-abdrakhmanova94/minicrm/actions) запускает быстрые тесты и отдельную проверку Docker Compose с PostgreSQL.

## Чек-лист оценки проекта

В таблице приведены максимумы по критериям. Фактические баллы выставляет преподаватель после проверки и защиты. [Официальный чек-лист](docs/Официальный_чеклист.md).

### 1. Задача пользователя и работа приложения · 10 баллов

| Критерий | Макс. | Реализация и проверка |
| --- | ---: | --- |
| Пользователь, задача и основной сценарий | 2 | [Сотрудник команды и обработка обращения](#2-пользователь-и-основной-сценарий) |
| Создание, просмотр, изменение и архивирование | 4 | [Создание клиента](backend/app/main.py#L29-L38), [создание обращения](backend/app/main.py#L75-L85), [просмотр обращения](backend/app/main.py#L63-L73), [редактирование](backend/app/main.py#L87-L96), [архивирование](backend/app/main.py#L98-L105), [браузер и проверка БД](docs/evidence/browser_check.txt) |
| Самостоятельный проход по интерфейсу | 2 | [Навигация](frontend/src/main.tsx#L195-L202), [подписи полей](frontend/src/overlays.tsx#L70-L94), [основной сценарий в Chrome](docs/evidence/browser_check.txt) |
| Загрузка, ошибка сохранения и сохранение ввода | 2 | [Загрузка и обработка ошибки](frontend/src/main.tsx#L90-L103), [отправка формы](frontend/src/overlays.tsx#L48-L69), [проверка при остановленном backend](docs/TEST_REPORT.md#дополнительные-проверки) |

### 2. База данных и развитие схемы · 12 баллов

| Критерий | Макс. | Реализация и проверка |
| --- | ---: | --- |
| Связанные таблицы, PK и FK | 3 | [Миграция 001: клиенты, обращения и события](backend/alembic/versions/001_initial.py#L9-L37), [схема связей](#таблицы-и-ограничения) |
| NOT NULL, CHECK, UNIQUE и проверка напрямую в PostgreSQL | 3 | [Ограничения в 001](backend/alembic/versions/001_initial.py#L9-L37), [проверка приоритета в 002](backend/alembic/versions/002_add_priority.py#L9-L13), [SQL-проверка](scripts/check_postgres.py#L134-L145), [результаты PostgreSQL](docs/evidence/postgres_integration.txt) |
| Записи сохраняются после перезапуска backend | 2 | [Постоянный том PostgreSQL](docker-compose.yml#L8-L13), [проверка повторного чтения](scripts/check_postgres.py#L97-L111), [результаты](docs/evidence/postgres_integration.txt) |
| Миграция со старыми записями | 3 | [Миграция 002](backend/alembic/versions/002_add_priority.py#L9-L13), [проверка старой записи в SQL и ORM](scripts/check_postgres.py#L58-L94), [результаты](docs/evidence/postgres_integration.txt) |
| Частый запрос, EXPLAIN и обоснование индекса | 1 | [Запрос списка с фильтром](backend/app/main.py#L63-L67), [составной индекс](backend/alembic/versions/002_add_priority.py#L13), [сохранённый EXPLAIN](docs/evidence/index_explain.txt), [обоснование](#индекс-и-частый-запрос) |

### 3. Транзакции и повторные действия · 10 баллов

| Критерий | Макс. | Реализация и проверка |
| --- | ---: | --- |
| Атомарное изменение статуса и запись истории | 4 | [UPDATE, INSERT и общий commit](backend/app/main.py#L108-L132), [правило корректности](#4-транзакция-и-правила-корректности) |
| Искусственная ошибка и откат обеих записей | 3 | [Сбой между изменениями и rollback](backend/app/main.py#L108-L132), [проверка состояния PostgreSQL](scripts/check_postgres.py#L112-L131), [HTTP и SQL до и после](docs/evidence/postgres_integration.txt) |
| Повтор и два параллельных запроса без дублей | 3 | [Условный UPDATE на сервере](backend/app/main.py#L108-L132), [ограничение уникальности события](backend/alembic/versions/001_initial.py#L30-L37), [скрипт параллельной проверки](scripts/check_parallel_postgres.py), [результат](docs/evidence/parallel_postgres.txt) |

### 4. Тестирование и исправление ошибок · 12 баллов

| Критерий | Макс. | Реализация и проверка |
| --- | ---: | --- |
| Выполнены восемь обязательных сценариев | 4 | [Отчёт по всем восьми сценариям](docs/TEST_REPORT.md), [автоматические тесты](backend/tests/test_required_cases.py) |
| Исходные данные, шаги, ожидание, факт и доказательство | 4 | [Таблица ожидаемых и фактических результатов](docs/TEST_REPORT.md#результаты-проверок-minicrm), [логи и скриншоты](docs/evidence/README.md) |
| Исправления и повторные проверки | 2 | [Дефекты и повторная проверка](docs/TEST_REPORT.md#дефекты-и-повторная-проверка), [регрессия частичного обновления и фильтра](backend/tests/test_required_cases.py#L31-L44) |
| Воспроизводимость на отдельной учебной БД | 2 | [Команды запуска тестов](#7-тесты), [изолированные SQLite-фикстуры](backend/tests/conftest.py), [проверка PostgreSQL](scripts/check_postgres.py), [запуск проверок в Actions](.github/workflows/tests.yml) |

| Обязательный тест | Код | Фактический результат и подтверждение |
| --- | --- | --- |
| 1. Основной сценарий и CRUD | [Тест](backend/tests/test_required_cases.py#L13-L29) | Запись создана, прочитана, изменена и архивирована. [Chrome и SQL](docs/evidence/browser_check.txt) |
| 2. Неверные и граничные данные | [Тест](backend/tests/test_required_cases.py#L46-L62) | Тема из 160 символов принята, некорректный ввод и отсутствующий клиент отклонены. [Pytest](docs/evidence/pytest_output.txt), [ограничения PostgreSQL](docs/evidence/postgres_integration.txt) |
| 3. Сохранность после перезапуска | [Проверка Docker](scripts/check_postgres.py#L97-L111) | После перезапуска прочитано то же обращение. [Результат](docs/evidence/postgres_integration.txt) |
| 4. Откат транзакции | [Тест](backend/tests/test_required_cases.py#L72-L87) | После HTTP 503 обращение открыто, событий закрытия 0. [Результат](docs/evidence/postgres_integration.txt) |
| 5. Повтор и параллельные запросы | [Скрипт](scripts/check_parallel_postgres.py) | После двух параллельных запросов и повтора в истории ровно одно закрытие. [Результат](docs/evidence/parallel_postgres.txt) |
| 6. Границы общей доски | [Тест](backend/tests/test_required_cases.py#L101-L108), [модель доступа](#2-пользователь-и-основной-сценарий) | Учебный список доступен локально, отсутствующая запись возвращает 404. [Pytest](docs/evidence/pytest_output.txt) |
| 7. Миграция со старыми данными | [Проверка PostgreSQL](scripts/check_postgres.py#L58-L94) | Сохранились ID, тема и связь, добавлен приоритет normal. [Результат](docs/evidence/postgres_integration.txt) |
| 8. Восстановление резервной копии | [Скрипт копирования и восстановления](scripts/check_backup.sh) | Совпали числа записей и хеши строк, FastAPI прочитал восстановленные данные. [Сверка](docs/evidence/restore_counts.txt), [API](docs/evidence/restored_api.txt) |

### 5. Безопасность и готовность к запуску · 10 баллов

| Критерий | Макс. | Реализация и проверка |
| --- | ---: | --- |
| Валидация backend и параметризованные операции | 2 | [Схемы Pydantic](backend/app/schemas.py#L5-L43), [ORM-запросы и проверка клиента](backend/app/main.py#L63-L96), [граничный тест](backend/tests/test_required_cases.py#L46-L62) |
| Модель доступа и вымышленные данные | 2 | [Правила общей доски](#2-пользователь-и-основной-сценарий), [локальный порт](docker-compose.yml#L32-L39), [синтетические данные](scripts/seed_demo.py) |
| Параметры запуска без действующих секретов | 1 | [Шаблон окружения](.env.example), [исключение локального .env](.gitignore), [переменные Docker Compose](docker-compose.yml#L1-L23) |
| Учебная копия, инструкция и подтверждение восстановления | 3 | [Дамп PostgreSQL](docs/evidence/minicrm_20261204_141615_1800.dump), [команда восстановления](#6-резервное-копирование-и-восстановление), [скрипт](scripts/restore_demo_backup.py), [сверка копии](docs/evidence/backup_result.txt), [API восстановленной БД](docs/evidence/restored_api.txt) |
| Воспроизводимый запуск из Git | 2 | [Команды запуска](#1-быстрый-запуск), [Compose](docker-compose.yml), [автоматическая миграция](backend/Dockerfile), [GitHub Actions](https://github.com/g-abdrakhmanova94/minicrm/actions) |

### 6. Работа с AI и защита проекта · 6 баллов

| Критерий | Макс. | Реализация и проверка |
| --- | ---: | --- |
| Два содержательных промпта с критериями | 2 | [Промпт на реализацию](docs/AI_PROMPTS.md#промпт-1--реализация), [промпт на проверку и исправление](docs/AI_PROMPTS.md#промпт-2--независимый-аудит-и-исправление) |
| Живой сценарий и проверка сбоя с выводом БД | 2 | [Сценарий защиты](docs/DEFENSE.md), [шаги для управляемого сбоя](#демонстрация-управляемого-сбоя), [команда просмотра SQL](scripts/demo_fault.sh). Демонстрируется на защите. |
| Устное объяснение структуры, транзакции и изменения AI | 2 | [Схема](#таблицы-и-ограничения), [транзакция](backend/app/main.py#L108-L132), [разбор изменения](docs/AI_PROMPTS.md#как-объяснить-предложенное-ai-изменение). Объясняется на защите. |

### Сверка комплекта сдачи

| Раздел | Ссылки по каждому пункту |
| --- | --- |
| Описание проекта | [Название и назначение](#minicrm), [пользователь и задача](#2-пользователь-и-основной-сценарий), [пользовательский сценарий](#2-пользователь-и-основной-сценарий), [функции](#3-архитектура) и [ограничения](#10-известные-ограничения), [модель доступа](#2-пользователь-и-основной-сценарий) |
| Код и запуск | [Рабочая версия](https://github.com/g-abdrakhmanova94/minicrm), [установка и запуск](#1-быстрый-запуск), [пример настроек](.env.example), [создание БД](docker-compose.yml#L1-L16) и [применение миграций](backend/Dockerfile), [учебные начальные данные](scripts/seed_demo.py) |
| База данных | [Схема и связи](#таблицы-и-ограничения), [ограничения](backend/app/models.py), [миграция](backend/alembic/versions/002_add_priority.py) и [проверка старых записей](scripts/check_postgres.py#L58-L94), [частый запрос и индекс](#индекс-и-частый-запрос) |
| Надёжность | [Транзакция](backend/app/main.py#L108-L132), [воспроизведение сбоя](#демонстрация-управляемого-сбоя), [повторы](docs/evidence/parallel_postgres.txt), [учебный дамп](docs/evidence/minicrm_20261204_141615_1800.dump), [инструкция восстановления](#6-резервное-копирование-и-восстановление) и [результат](docs/evidence/backup_result.txt) |
| Проверки и работа с AI | [Восемь кейсов и фактические результаты](docs/TEST_REPORT.md), [подтверждения](docs/evidence/README.md), [исправления и повторные тесты](docs/TEST_REPORT.md#дефекты-и-повторная-проверка), [два промпта и объяснение изменений](docs/AI_PROMPTS.md) |
| Демонстрация | [Запуск](#1-быстрый-запуск), [основной сценарий](#2-пользователь-и-основной-сценарий), [откат](#демонстрация-управляемого-сбоя), [вывод записей БД](scripts/demo_fault.sh) и [объяснение результата](docs/DEFENSE.md) |
