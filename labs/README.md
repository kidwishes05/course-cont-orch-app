# Персональный ассистент — лабораторная работа №5

| Работа | Тема | Предыдущая работа | Результат | Мин. / макс. |
|---|---|---|---|---|
| [ЛР №1](01-docker.md) | Docker и диагностика | Создайте форк и окружение | `lab-1`, PDF и LaTeX | 2,5 / 5 |
| [ЛР №2](02-docker-image.md) | Образы и Dockerfile | ЛР №1 | `lab-2`, PDF | 5 / 10 |
| [ЛР №3](03-persistence.md) | Данные и сети | ЛР №2 | `lab-3`, PDF | 5 / 10 |
| [ЛР №4](04-compose.md) | Docker Compose | ЛР №3 | `lab-4`, PDF | 7,5 / 15 |
| [ЛР №5](05-kubernetes.md) | Kubernetes | ЛР №4 | `lab-5`, PDF | 7,5 / 15 |
| [ЛР №6](06-k8s-cicd.md) | Два узла и CI/CD | ЛР №5 | `lab-6`, PDF и ссылка на CI | 7,5 / 15 |

## Быстрый запуск

Нужны Docker Desktop с готовым движком, Git, minikube и kubectl. Кластеру выделяются 2 CPU и 4096 МБ памяти. Выполняйте команды из `solutions/assist-py/` ветки `lab-5`.

```bash
minikube start -p pantyukhov-lab5 --driver=docker --cpus=2 --memory=4096
kubectl config use-context pantyukhov-lab5
docker build -f Dockerfile.optimized -t pantyukhov-assistant:lab5 .
minikube image load pantyukhov-assistant:lab5 -p pantyukhov-lab5
kubectl apply -f k8s/namespace.yaml
kubectl config set-context --current --namespace=pantyukhov-lab5
```

Образ приложения загружается в minikube локально; публикация на Docker Hub для этого варианта не нужна. Манифест приложения использует `imagePullPolicy: IfNotPresent`. При повторной сборке с тем же тегом загрузите обновлённый образ и перезапустите Deployment.
Создайте локальный Secret, если файл ещё не существует:

```bash
cp -n k8s/app-secret.example.yaml k8s/app-secret.yaml
chmod 600 k8s/app-secret.yaml
nano k8s/app-secret.yaml
```

Заполните `APP_SECRET` и `POSTGRES_PASSWORD`. При существующем PVC используйте действующий пароль PostgreSQL. Проверить исключение файла из Git можно командой `git check-ignore -v k8s/app-secret.yaml` в рабочем Git-репозитории.

Примените namespace, затем конфигурацию, хранилище и зависимости, после них приложение:

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/app-configmap.yaml -f k8s/app-secret.yaml
kubectl apply -f k8s/postgres-pvc.yaml -f k8s/postgres-deployment.yaml -f k8s/postgres-service.yaml
kubectl apply -f k8s/redis-deployment.yaml -f k8s/redis-service.yaml
kubectl rollout status deployment/pantyukhov-postgres --timeout=180s
kubectl rollout status deployment/pantyukhov-redis --timeout=180s
kubectl apply -f k8s/app-deployment.yaml -f k8s/app-service.yaml
kubectl rollout status deployment/pantyukhov-assistant --timeout=300s
kubectl get pods -o wide
kubectl get pvc
kubectl get services
```

Ожидаются поды `Running` и `Ready`, PVC `Bound`, сервис приложения с NodePort `30037`. При таймауте ожидания сначала изучите состояние и события; повторное удаление ресурсов обычно не требуется.

## Доступ к приложению

В отдельном терминале WSL2 выполните:

```bash
minikube service pantyukhov-assistant -p pantyukhov-lab5 -n pantyukhov-lab5 --url
```

Оставьте процесс работающим. Скопируйте выведенный адрес в другой терминал как `BASE_URL`. Например, в выполненной работе использовался `http://127.0.0.1:34031`; порт туннеля динамический и отличается от NodePort `30037`.

```bash
export BASE_URL=http://127.0.0.1:34031
```

Замените пример своим текущим адресом и выполните команды раздела «Проверка API». В `/` и `/health` имя `hostname` должно соответствовать поду из `kubectl get pods`.

## Диагностика и повторный запуск

```bash
kubectl describe deployment pantyukhov-assistant
kubectl logs deployment/pantyukhov-assistant --tail=100
kubectl get events --sort-by=.metadata.creationTimestamp
kubectl get pods -l app=pantyukhov-assistant -o wide
```

Чтобы проверить пробы и `Ready: True`, выполните `kubectl describe pod` с текущим именем пода приложения.

В работе Redis временно находился в `ImagePullBackOff` после ошибки загрузки. Образ был загружен локально:

```bash
docker pull redis:7-alpine
minikube image load redis:7-alpine -p pantyukhov-lab5
kubectl rollout restart deployment/pantyukhov-redis
kubectl rollout status deployment/pantyukhov-redis --timeout=180s
```

Для обычной остановки используйте `minikube stop -p pantyukhov-lab5`, для продолжения — `minikube start -p pantyukhov-lab5` и проверьте текущий context/namespace. Удаление профиля или PVC для остановки не требуется.

PVC ЛР5 независим от Docker volume ЛР3–ЛР4. Миграция прежних заметок не выполнялась. В работе подтверждено создание и чтение новой заметки в Kubernetes; отдельный тест восстановления после удаления кластера не проводился.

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

## Kubernetes

В ЛР5 стек перенесён в minikube. Профиль и namespace — `pantyukhov-lab5`; образ `pantyukhov-assistant:lab5` загружался напрямую через `minikube image load`.

| Ресурс | Назначение |
| --- | --- |
| `pantyukhov-config` | ConfigMap: владелец, порт, имя БД, пользователь БД, URL Redis и TTL |
| `pantyukhov-secret` | Secret: ключ приложения и пароль PostgreSQL |
| `pantyukhov-pgdata` | PVC 1 GiB, ReadWriteOnce |
| `pantyukhov-postgres` | Deployment и внутренний Service PostgreSQL |
| `pantyukhov-redis` | Deployment и внутренний Service Redis |
| `pantyukhov-assistant` | Deployment и Service NodePort |

Приложение подключается к `pantyukhov-postgres:5432` и `pantyukhov-redis:6379`. Service приложения использует порт `8037`, NodePort — `30037`. В ЛР5 создана одна реплика приложения, в ЛР6 — четыре.

Пробы приложения обращаются к `/health`: readiness определяет готовность принимать трафик, liveness может привести к перезапуску контейнера после серии неудач. Установлены requests `100m` CPU / `128Mi` RAM и limits `500m` CPU / `256Mi` RAM. Проверка зависимостей в liveness означает, что длительный отказ БД или Redis также может вызвать перезапуски приложения.

Настоящий `k8s/app-secret.yaml` создаётся локально из `app-secret.example.yaml` и исключён из Git. Применяется явный список манифестов: пример Secret имеет то же имя ресурса и не должен перезаписать рабочие значения при применении всего каталога.

В ответах `/` и `/health` добавлены `hostname` и `server_time`; `hostname` позволяет определить ответивший под. Ingress в выполненной работе не настраивался.

Локальные `.env`, настоящий `app-secret.yaml`, kubeconfig и токены не включаются в публичные материалы. Учебные значения из примеров следует заменить в локальной конфигурации.
