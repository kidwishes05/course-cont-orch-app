# Персональный ассистент — лабораторная работа №4

Все работы хранятся в своём публичном форке, включая ЛР №1. PDF и исходники LaTeX находятся в `solutions/reports/lab-N/`, приложение начиная с ЛР №2 в `solutions/assist-py/`.

| Работа | Тема | Предыдущая работа | Результат | Мин. / макс. |
|---|---|---|---|---|
| [ЛР №1](01-docker.md) | Docker и диагностика | Создайте форк и окружение | `lab-1`, PDF и LaTeX | 2,5 / 5 |
| [ЛР №2](02-docker-image.md) | Образы и Dockerfile | ЛР №1 | `lab-2`, PDF | 5 / 10 |
| [ЛР №3](03-persistence.md) | Данные и сети | ЛР №2 | `lab-3`, PDF | 5 / 10 |
| [ЛР №4](04-compose.md) | Docker Compose | ЛР №3 | `lab-4`, PDF | 7,5 / 15 |
| [ЛР №5](05-kubernetes.md) | Kubernetes | ЛР №4 | `lab-5`, PDF | 7,5 / 15 |
| [ЛР №6](06-k8s-cicd.md) | Два узла и CI/CD | ЛР №5 | `lab-6`, PDF и ссылка на CI | 7,5 / 15 |

## Быстрый запуск

Нужны Docker Compose v2, Docker Engine, исходники приложения и оба Compose-файла. Проверьте `docker compose version`. Перед запуском остановите прежние контейнеры ЛР3 с теми же именами и освободите порты. Два экземпляра PostgreSQL не должны одновременно использовать `pantyukhov-pgdata`.

Локальные параметры хранятся в `.env`. Если `.env.example` уже добавлен из комплекта отчёта ЛР4, скопируйте его:

```bash
cp -n .env.example .env
```

В коммите практической части ЛР4 `.env.example` ещё отсутствовал; шаблон подготовлен в материалах отчёта. Если его нет рядом с Compose-файлом, создайте `.env` по таблице:

| Переменная | Значение или назначение |
| --- | --- |
| `APP_OWNER` | `pantyukhov` |
| `APP_SECRET` | Локальный ключ приложения |
| `APP_PORT` | `8037` |
| `POSTGRES_USER` | `user_472337` |
| `POSTGRES_PASSWORD` | Локальный пароль БД; для существующего volume — прежний пароль |
| `POSTGRES_DB` | `pantyukhov37` |
| `PG_PORT` | `5467` |
| `REDIS_PORT` | `6407` |
| `CACHE_TTL` | `120` |

Не оставляйте в локальной конфигурации значения `replace_with_...`. Для пароля, включённого в DATABASE_URL, учитывайте URL-кодирование специальных символов.

Сеть и volume объявлены `external: true`: Compose их не создаёт. Сначала проверьте наличие через `docker network inspect pantyukhov-backend` и `docker volume inspect pantyukhov-pgdata`, затем создайте отсутствующие ресурсы:

```bash
docker network create pantyukhov-backend
docker volume create pantyukhov-pgdata
```

Обычный запуск и проверка:

```bash
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
docker compose logs --tail 100 db redis app
export BASE_URL=http://localhost:8037
```

Ожидаются три запущенных здоровых контейнера. Образы БД и Redis при первом запуске скачиваются из реестра.

## Масштабирование до трёх экземпляров

Сначала остановите основную конфигурацию, сохранив внешний volume:

```bash
docker compose down
docker compose -f docker-compose.scale.yml up -d --build --scale app=3 --wait --wait-timeout 180
docker compose -f docker-compose.scale.yml ps
docker compose -f docker-compose.scale.yml port --index 1 app 8037
docker compose -f docker-compose.scale.yml port --index 2 app 8037
docker compose -f docker-compose.scale.yml port --index 3 app 8037
```

По выведенным портам проверьте `/health` каждого экземпляра. Сделайте запрос `/weather/London` сначала через первый экземпляр, затем через второй и третий: после первого успешного обращения к API остальные должны использовать общий кэш. В работе порты были `60798`, `60799`, `60800`; при новом запуске они могут отличаться.

Возврат к одному экземпляру:

```bash
docker compose -f docker-compose.scale.yml down
docker compose up -d --build --wait --wait-timeout 180
```

## Остановка и диагностика

`docker compose stop` останавливает контейнеры, `docker compose start` запускает сохранённые контейнеры. `docker compose down` удаляет контейнеры проекта; внешний volume PostgreSQL сохраняется. Кэш Redis после пересоздания не гарантируется.

Для диагностики используйте `docker compose ps`, `docker compose logs --tail 100 app` и `docker network inspect pantyukhov-backend`. Ошибки скачивания `EOF` сами по себе не определяют причину: проверяйте DNS, доступ к реестру и повторный запрос.

## Проверка API

Задайте `BASE_URL` адресом запущенного приложения. Следующие команды выполняются в одном Bash-сеансе:

```bash
curl -fsS --connect-timeout 5 --max-time 20 "$BASE_URL/"
curl -fsS --connect-timeout 5 --max-time 20 "$BASE_URL/health"
curl -fsS --connect-timeout 5 --max-time 20 "$BASE_URL/me"
curl -fsS --connect-timeout 5 --max-time 20 -X POST "$BASE_URL/notes" \
  -H 'Content-Type: application/json' -d '{"text":"Проверка заметок pantyukhov"}'
curl -fsS --connect-timeout 5 --max-time 20 "$BASE_URL/notes"
```

Ожидается ответ владельца `pantyukhov`, успешное создание заметки и её наличие в списке. Каждый POST добавляет новую запись.

С ЛР4 доступны Redis-кэш и его статистика:

```bash
curl -fsS --connect-timeout 5 --max-time 30 "$BASE_URL/weather/Moscow"
curl -fsS --connect-timeout 5 --max-time 30 "$BASE_URL/weather/Moscow"
curl -fsS --connect-timeout 5 --max-time 20 "$BASE_URL/cache/stats"
```

Если город ещё не закэширован, первый успешный запрос возвращает `source: api`, следующий — `source: cache`. Если ключ уже существует, дождитесь истечения TTL или выберите другой город. Для получения погоды нужен доступ к внешнему API.

В ЛР4 `/health` сообщает об успешном подключении БД и Redis строковыми статусами; в ЛР5–ЛР6 успешный ответ содержит `database: connected` и `redis: true`.

## Docker: сборка образа

Начиная с ЛР2 используются два Dockerfile:

| Файл | Назначение |
| --- | --- |
| `Dockerfile` | Базовая сборка на Python 3.11 slim |
| `Dockerfile.optimized` | Multi-stage, установка зависимостей без кэша pip, проверка `/health` |
| `.dockerignore` | Исключение Git, локального окружения, кэшей и других ненужных файлов из контекста |
| `.gitignore` | Исключение локальных секретов и служебных файлов из Git |

`requirements.txt` копируется до исходного кода, чтобы изменение приложения не требовало повторной установки неизменившихся зависимостей. Команды сборки выполняются из каталога приложения:

```bash
docker build -t pantyukhov-assistant:v1 .
docker build -f Dockerfile.optimized -t pantyukhov-assistant:final .
```

В ЛР2 размер базового образа составлял около 286,1 МБ, оптимизированного до добавления curl — около 242,4 МБ. Установка curl для HEALTHCHECK увеличила финальный образ примерно до 261,0 МБ. Это результаты конкретных сборок ЛР2; размеры последующих версий могут отличаться.

Docker HEALTHCHECK показывает состояние контейнера. В Kubernetes отдельно настраиваются readinessProbe и livenessProbe.

## Хранение данных

В ЛР3 заметки перенесены в PostgreSQL. Приложение использует `asyncpg`, создаёт таблицу заметок при запуске и обращается к БД через `DATABASE_URL`.

| Ресурс ЛР3–ЛР4 | Назначение |
| --- | --- |
| Docker volume `pantyukhov-pgdata` | Данные PostgreSQL в `/var/lib/postgresql/data` |
| Docker network `pantyukhov-backend` | Связь приложения и БД по именам; в ЛР4 также Redis |
| Bind mount `./config:/app/config:ro` | Доступ контейнера к `config/app.conf` только для чтения |

В ЛР3 проверено сохранение заметок после пересоздания контейнеров приложения и PostgreSQL с прежним volume. В финальной конфигурации ЛР3 БД не публикуется на хост: приложение подключается к `pantyukhov-postgres:5432` внутри пользовательской сети.

Изменение `config/app.conf` на хосте видно внутри контейнера без пересборки. В выполненной реализации приложение этот файл не разбирает: изменение `maintenance_mode` демонстрирует bind mount, но не включает режим обслуживания API.

Проверка имени PostgreSQL из временного Alpine была успешной внутри `pantyukhov-backend` и неуспешной вне неё. Это проверка Docker DNS и связности; она не доказывает полную сетевую изоляцию.

В Kubernetes данные размещаются в отдельном PVC. Совпадение имени `pantyukhov-pgdata` с Docker volume не означает перенос данных между ними.

## Docker Compose

В ЛР4 добавлены `docker-compose.yml`, `docker-compose.scale.yml` и Redis-кэш погоды. Compose-проект называется `pantyukhov-lab4`.

| Сервис | Назначение | Порт хоста → порт контейнера |
| --- | --- | --- |
| `app` | FastAPI | `8037 → 8037` |
| `db` | PostgreSQL 15 | `5467 → 5432` |
| `redis` | Redis 7 Alpine | `6407 → 6379` |

Внутри сети приложение использует `db:5432` и `redis:6379`, а не опубликованные порты хоста. `depends_on` с `service_healthy` ожидает успешных healthcheck БД и Redis перед запуском приложения; постоянную доступность зависимостей он не гарантирует.

Заметки хранятся в PostgreSQL. Погода кэшируется в общем Redis с TTL 120 секунд: первый запрос возвращает `source: api`, повторный до истечения TTL — `source: cache`. `/cache/stats` показывает владельца, число и список кэшированных городов. Redis не имеет постоянного тома; кэш может быть потерян при пересоздании контейнера.

В ЛР4 три экземпляра приложения запускались отдельным файлом `docker-compose.scale.yml`, без фиксированного `container_name` у `app` и с динамическими портами хоста. Обратный прокси или единый балансировщик для Compose не настраивался.

При запуске Compose из последующих веток он собирает код текущей ветки. Для точного воспроизведения состояния ЛР4 используйте ветку `lab-4`.
