# Персональный ассистент — лабораторная работа №3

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

Проверьте существующие ресурсы: при продолжении предыдущего запуска повторно создавать сеть и контейнеры не нужно.

```bash
docker ps -a
docker volume inspect pantyukhov-pgdata
docker network inspect pantyukhov-backend
```

Для первого запуска создайте отсутствующие ресурсы:

```bash
docker volume create pantyukhov-pgdata
docker network create pantyukhov-backend
docker build -t pantyukhov-assistant:v3 .
read -rsp 'Пароль PostgreSQL: ' POSTGRES_PASSWORD; printf '\n'
read -rsp 'Ключ приложения: ' APP_SECRET; printf '\n'
docker run -d --name pantyukhov-postgres --network pantyukhov-backend \
  -e POSTGRES_USER=user_472337 -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  -e POSTGRES_DB=pantyukhov37 \
  -v pantyukhov-pgdata:/var/lib/postgresql/data postgres:15
docker exec pantyukhov-postgres pg_isready -U user_472337 -d pantyukhov37
```

Дождитесь готовности БД, повторяя последнюю команду. Если volume уже инициализирован, вводите установленный ранее пароль: изменение `POSTGRES_PASSWORD` у нового контейнера не меняет пароль в существующей базе. Для пароля в приведённом URL используйте символы, не требующие URL-кодирования, либо закодируйте специальные символы.

```bash
docker run -d --name pantyukhov-assistant --network pantyukhov-backend \
  -p 8037:8037 -e PORT=8037 -e APP_OWNER=pantyukhov \
  -e APP_SECRET="$APP_SECRET" \
  -e DATABASE_URL="postgresql://user_472337:$POSTGRES_PASSWORD@pantyukhov-postgres:5432/pantyukhov37" \
  -v "$PWD/config:/app/config:ro" pantyukhov-assistant:v3
unset POSTGRES_PASSWORD APP_SECRET
export BASE_URL=http://localhost:8037
```

| Переменная | Назначение |
| --- | --- |
| `PORT=8037` | Порт приложения |
| `APP_OWNER=pantyukhov` | Владелец заметок и ответов API |
| `APP_SECRET` | Ключ учебного эндпоинта |
| `DATABASE_URL` | Подключение к PostgreSQL по имени контейнера и внутреннему порту `5432` |

Изначально в ЛР3 также проверялось подключение через `host.docker.internal:5467` с опубликованным портом БД. Финальный вариант выше использует прямую связь контейнеров и не публикует PostgreSQL на хост.

## Проверка заметок и персистентности

```bash
curl -fsS --max-time 20 "$BASE_URL/health"
curl -fsS --max-time 20 -X POST "$BASE_URL/notes" \
  -H 'Content-Type: application/json' -d '{"text":"ЛР3: данные в БД"}'
curl -fsS --max-time 20 "$BASE_URL/notes"
docker exec pantyukhov-assistant cat /app/config/app.conf
docker run --rm --network pantyukhov-backend alpine:3.18 ping -c 2 pantyukhov-postgres
```

Ожидается `database: connected` и созданная заметка. Для повторения теста персистентности сохраните список заметок, остановите и удалите контейнер приложения, затем создайте его прежней командой с теми же настройками. Повторный GET `/notes` должен вернуть прежние записи. В работе отдельно пересоздавался и PostgreSQL с тем же volume — записи сохранились.

## Остановка и повторный запуск

```bash
docker stop pantyukhov-assistant pantyukhov-postgres
```

Повторно запустите PostgreSQL через `docker start pantyukhov-postgres`, дождитесь `pg_isready`, затем выполните `docker start pantyukhov-assistant`. Volume удалять не нужно. Два сервера PostgreSQL не должны одновременно использовать один каталог данных.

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
