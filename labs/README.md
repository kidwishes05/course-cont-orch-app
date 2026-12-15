# Персональный ассистент — лабораторная работа №2

| Работа | Тема | Предыдущая работа | Результат | Мин. / макс. |
|---|---|---|---|---|
| [ЛР №1](01-docker.md) | Docker и диагностика | Создайте форк и окружение | `lab-1`, PDF и LaTeX | 2,5 / 5 |
| [ЛР №2](02-docker-image.md) | Образы и Dockerfile | ЛР №1 | `lab-2`, PDF | 5 / 10 |
| [ЛР №3](03-persistence.md) | Данные и сети | ЛР №2 | `lab-3`, PDF | 5 / 10 |
| [ЛР №4](04-compose.md) | Docker Compose | ЛР №3 | `lab-4`, PDF | 7,5 / 15 |
| [ЛР №5](05-kubernetes.md) | Kubernetes | ЛР №4 | `lab-5`, PDF | 7,5 / 15 |
| [ЛР №6](06-k8s-cicd.md) | Два узла и CI/CD | ЛР №5 | `lab-6`, PDF и ссылка на CI | 7,5 / 15 |

## Быстрый запуск

Персональный порт ЛР2 — **5467**. Это порт приложения в данной работе; переход на `8037` выполнен в ЛР3.

```bash
docker build -f Dockerfile.optimized -t pantyukhov-assistant:final .
read -rsp 'Ключ учебного приложения: ' APP_SECRET; printf '\n'
docker run -d --name pantyukhov-assistant-final -p 5467:5467 \
  -e PORT=5467 -e APP_OWNER=pantyukhov -e APP_SECRET="$APP_SECRET" \
  pantyukhov-assistant:final
```

| Переменная | Назначение | Значение |
| --- | --- | --- |
| `PORT` | Порт HTTP внутри контейнера | `5467` |
| `APP_OWNER` | Владелец приложения | `pantyukhov` |
| `APP_SECRET` | Ключ учебного эндпоинта | Вводится локально по персональной формуле из задания |

## Проверка приложения и HEALTHCHECK

```bash
curl -fsS --max-time 20 http://localhost:5467/
curl -fsS --max-time 20 http://localhost:5467/me
curl -fsS --max-time 20 -X POST http://localhost:5467/notes \
  -H 'Content-Type: application/json' -d '{"text":"Проверка ЛР2"}'
curl -fsS --max-time 20 http://localhost:5467/notes
curl -fsS --max-time 20 "http://localhost:5467/secret/$APP_SECRET"
unset APP_SECRET
docker inspect pantyukhov-assistant-final --format '{{.State.Health.Status}}'
```

Ожидаются персонализация `pantyukhov`, сохранённая заметка и флаг `LAB2_SUCCESS_PANTYUKHOV`. После инициализации и очередной проверки Docker должен показать `healthy`; первоначальный статус `starting` допустим.

HEALTHCHECK выполняется каждые 30 секунд, timeout — 5 секунд, start-period — 10 секунд, retries — 3. Для HTTP-проверки в финальном образе установлен curl.

## Теги и управление контейнером

```bash
docker tag pantyukhov-assistant:final pantyukhov-assistant:1.0.0
docker tag pantyukhov-assistant:final pantyukhov-assistant:$(date +%Y%m%d)
docker images pantyukhov-assistant
docker stop pantyukhov-assistant-final
docker start pantyukhov-assistant-final
```

Дополнительные теги ссылаются на тот же образ и сами по себе не создают новую сборку. Для просмотра ошибок используйте `docker logs --tail 100 pantyukhov-assistant-final`. Перед созданием контейнера с тем же именем проверьте `docker ps -a`; удалять все ресурсы Docker не требуется.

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

## Материалы работы

[Отчёт, исходники LaTeX и скриншоты](../reports/lab-2/) расположены отдельно от приложения. PDF добавляется после сборки отчёта. Команды и результаты в этом README относятся к ветке `lab-2`.

Локальные `.env`, настоящий `app-secret.yaml`, kubeconfig и токены не включаются в публичные материалы. Учебные значения из примеров следует заменить в локальной конфигурации.
