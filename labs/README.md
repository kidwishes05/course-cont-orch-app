# Персональный ассистент — лабораторная работа №6

[![CI](https://github.com/kidwishes05/course-cont-orch-app/actions/workflows/ci.yml/badge.svg?branch=lab-6)](https://github.com/kidwishes05/course-cont-orch-app/actions/workflows/ci.yml)

| Работа | Тема | Предыдущая работа | Результат | Мин. / макс. |
|---|---|---|---|---|
| [ЛР №1](01-docker.md) | Docker и диагностика | Создайте форк и окружение | `lab-1`, PDF и LaTeX | 2,5 / 5 |
| [ЛР №2](02-docker-image.md) | Образы и Dockerfile | ЛР №1 | `lab-2`, PDF | 5 / 10 |
| [ЛР №3](03-persistence.md) | Данные и сети | ЛР №2 | `lab-3`, PDF | 5 / 10 |
| [ЛР №4](04-compose.md) | Docker Compose | ЛР №3 | `lab-4`, PDF | 7,5 / 15 |
| [ЛР №5](05-kubernetes.md) | Kubernetes | ЛР №4 | `lab-5`, PDF | 7,5 / 15 |
| [ЛР №6](06-k8s-cicd.md) | Два узла и CI/CD | ЛР №5 | `lab-6`, PDF и ссылка на CI | 7,5 / 15 |

## CI/CD и кластер

Работа выполнена самостоятельно на двух ВМ VirtualBox. Git и GitHub CLI использовались в WSL2; управление кластером — через SSH на master. Автоматизированы проверка кода, сборка и публикация образа. Выкатка образа в кластер выполняется вручную через `kubectl`.

| Узел | IP в лабораторной | Конфигурация | Назначение |
| --- | --- | --- | --- |
| `pantyukhov-master` | `192.168.2.118` | 2 CPU, 4 ГБ RAM, диск 30 ГБ | k3s server/control plane, метка `role=db`, PostgreSQL и поды приложения |
| `pantyukhov-worker` | `192.168.2.119` | 2 CPU, 4 ГБ RAM, диск 30 ГБ | k3s agent, метка `role=app`, поды приложения; Redis фактически размещён здесь |

Обе ВМ используют Ubuntu Server 24.04.5 LTS и сетевой мост через Wi-Fi. Интерфейс — `enp0s3`, сеть — `192.168.2.0/24`, шлюз — `192.168.2.1`. Адреса получены по DHCP: перед повторным запуском проверьте их. Ниже приведены адреса выполненной работы.

```mermaid
flowchart LR
    W[WSL2: Git и gh] -->|push| G[GitHub Actions]
    G -->|публикация образа| R[GHCR: SHA-теги]
    W -->|SSH и копирование манифестов| M[master: 192.168.2.118]
    M <-->|k3s и Flannel| N[worker: 192.168.2.119]
    R -->|загрузка образа| M
    R -->|загрузка образа| N
    C[Клиент: NodePort 30037] --> M
    C --> N
```

Версия k3s — `v1.37.3+k3s1`; namespace — `pantyukhov-lab6`. API Kubernetes доступен на `192.168.2.118:6443`. Между узлами нужны TCP 6443, TCP 10250 и UDP 8472; для приложения используется TCP 30037. Подключение по SSH — TCP 22.

## Подготовка и установка k3s

Если кластер уже установлен, переходите к проверке узлов и kubeconfig. Повторно запускать установку для обычного продолжения работы не требуется.

На обеих ВМ проверьте имя, IP и наличие curl:

```bash
hostname
ip -4 addr show enp0s3
command -v curl
swapon --show
```

В лабораторной swap отключён командой `sudo swapoff -a`, а строка `/swap.img` закомментирована в `/etc/fstab` после резервного копирования файла в `/etc/fstab.before-k3s`. Для нового узла также исключите повторное включение swap при загрузке, сохранив исходный fstab. UFW в выполненной работе был неактивен.

На master:

```bash
ping -c 3 192.168.2.119
curl -fL --retry 3 https://get.k3s.io -o install-k3s.sh
sudo env INSTALL_K3S_VERSION='v1.37.3+k3s1' \
  INSTALL_K3S_EXEC='server --node-name pantyukhov-master --node-ip 192.168.2.118 --tls-san 192.168.2.118 --flannel-iface enp0s3' \
  sh install-k3s.sh
sudo systemctl is-active k3s
sudo cat /var/lib/rancher/k3s/server/node-token
```

Последняя команда выводит токен присоединения: перенесите его только в локальный сеанс worker, не добавляйте в README, скриншоты и Git.

На worker:

```bash
ping -c 3 192.168.2.118
curl -fL --retry 3 https://get.k3s.io -o install-k3s.sh
read -rsp 'Вставь токен master и нажми Enter: ' K3S_TOKEN; printf '\n'
sudo env K3S_URL='https://192.168.2.118:6443' K3S_TOKEN="$K3S_TOKEN" \
  INSTALL_K3S_VERSION='v1.37.3+k3s1' \
  INSTALL_K3S_EXEC='agent --node-name pantyukhov-worker --node-ip 192.168.2.119 --flannel-iface enp0s3' \
  sh install-k3s.sh
unset K3S_TOKEN
sudo systemctl is-active k3s-agent
```

В `read` вставляется только сам токен, без окружающих кавычек. Кавычки вокруг `$K3S_TOKEN` в следующей команде сохраняются.

## Kubeconfig и роли узлов

На master, под пользователем `artem`:

```bash
mkdir -p ~/.kube
sudo install -m 600 -o "$(id -u)" -g "$(id -g)" \
  /etc/rancher/k3s/k3s.yaml ~/.kube/pantyukhov-lab6.yaml
export KUBECONFIG="$HOME/.kube/pantyukhov-lab6.yaml"
kubectl wait --for=condition=Ready node/pantyukhov-worker --timeout=180s
kubectl label node pantyukhov-master role=db --overwrite
kubectl label node pantyukhov-worker role=app --overwrite
kubectl get nodes -o wide -L role
```

Оба узла должны быть `Ready` с разными IP. При новом SSH-сеансе повторите `export KUBECONFIG=...`; заново копировать файл обычно не нужно. Этот kubeconfig отделён от конфигурации minikube в WSL2.

PostgreSQL закреплён за `role=db`; PVC использует `local-path`. Данные находятся на конкретном узле и автоматически на worker не реплицируются. У приложения нет nodeSelector: четыре реплики распределяются через `topologySpreadConstraints` по hostname узлов, `maxSkew: 1`, `DoNotSchedule`.

Первоначально приложение разместилось 2+2. После обновления и отката наблюдалось 1+3. Ограничения учитываются при планировании новых подов и не выполняют постоянную перебалансировку уже работающих реплик.

## GitHub Actions и GHCR

Workflow находится в `.github/workflows/ci.yml` от корня репозитория. Он запускается при push в `main` и `lab-6`, а также вручную через `workflow_dispatch`.

| Job | Действия |
| --- | --- |
| `test` | Python 3.11, установка зависимостей, `python -m compileall app` |
| `build-and-push` | После успешного `test`: Buildx/QEMU, сборка `Dockerfile.optimized`, публикация в GHCR |

`compileall` проверяет синтаксис Python; это не набор функциональных или интеграционных тестов. Образ собирается для `linux/amd64` и `linux/arm64`. Авторизация в GHCR использует встроенный `GITHUB_TOKEN` с разрешением `packages: write`.

Образ: `ghcr.io/kidwishes05/course-cont-orch-app`. Пакет выставлен Public. CI создаёт `latest` и `sha-<короткий SHA>`; для Deployment выбран фиксированный SHA-тег.

Успешные запуски:

- [Первичная настройка CI — bcedafa](https://github.com/kidwishes05/course-cont-orch-app/actions/runs/49659230636).
- [Новое приветствие — 73c123f](https://github.com/kidwishes05/course-cont-orch-app/actions/runs/49663975251).

Анонимная загрузка первоначального образа проверена на обеих ВМ:

```bash
sudo k3s crictl pull ghcr.io/kidwishes05/course-cont-orch-app:sha-bcedafa
```

При ошибке DNS проверьте `resolvectl query ghcr.io`; при долгой загрузке посмотрите текущий вывод и состояние сети. Пересоздавать кластер из-за ошибки загрузки не требуется.

## Развёртывание приложения

Исходники Git ведутся в WSL2. На master каталог манифестов создавался отдельно, полный репозиторий там не клонировался.

На master:

```bash
mkdir -p ~/course-cont-orch-app/solutions/assist-py/k8s
chmod 700 ~/course-cont-orch-app/solutions/assist-py/k8s
```

В WSL2 из корня репозитория скопируйте манифесты ветки `lab-6`:

```bash
scp solutions/assist-py/k8s/*.yaml artem@192.168.2.118:~/course-cont-orch-app/solutions/assist-py/k8s/
```

Если среди файлов уже есть заполненный `app-secret.yaml`, он также копируется по защищённому SSH-каналу. Повторное копирование может заменить одноимённые файлы на master; сохраните нужную локальную конфигурацию перед обновлением.

Далее на master:

```bash
export KUBECONFIG="$HOME/.kube/pantyukhov-lab6.yaml"
cd ~/course-cont-orch-app/solutions/assist-py
kubectl apply -f k8s/namespace.yaml
kubectl config set-context --current --namespace=pantyukhov-lab6
```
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

## Проверка двух узлов и балансировки

Команды выполняются на master; NodePort доступен по IP обоих узлов:

```bash
export BASE_URL=http://192.168.2.118:30037
curl -fsS --connect-timeout 5 --max-time 20 "$BASE_URL/health"
curl -fsS --connect-timeout 5 --max-time 20 http://192.168.2.119:30037/
for i in $(seq 1 10); do
  curl -fsS --connect-timeout 5 --max-time 20 http://192.168.2.119:30037/ |
    python3 -c 'import json,sys; print(json.load(sys.stdin)["hostname"])'
done
```

Повторите обращения к обоим IP с worker. В серии запросов должны встречаться разные имена подов; точного чередования не требуется. В выполненной серии ответили все четыре реплики.

Общая БД и кэш проверяются через разные узлы:

```bash
curl -fsS --max-time 30 http://192.168.2.118:30037/weather/Moscow
curl -fsS --max-time 30 http://192.168.2.119:30037/weather/Moscow
curl -fsS --max-time 20 -X POST http://192.168.2.118:30037/notes \
  -H 'Content-Type: application/json' -d '{"text":"ЛР6: кластер из двух узлов"}'
curl -fsS --max-time 20 http://192.168.2.119:30037/notes
```

При отсутствии ключа погоды ожидается переход `api → cache`; созданная заметка должна читаться через другой узел.

## Обновление и откат

В WSL2 внесите изменение исходного кода, выполните commit/push в `lab-6` и дождитесь успешных jobs в Actions. После публикации нового SHA-тега на master выполните:

```bash
kubectl set image deployment/pantyukhov-assistant \
  app=ghcr.io/kidwishes05/course-cont-orch-app:sha-73c123f
kubectl rollout status deployment/pantyukhov-assistant --timeout=300s
kubectl get deployment pantyukhov-assistant -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
curl -fsS --max-time 20 http://192.168.2.118:30037/
kubectl rollout history deployment/pantyukhov-assistant
```

Здесь `sha-73c123f` — фактически проверенный образ с приветствием «ЛР6: обновление через CI/CD». Для следующего изменения подставьте его новый SHA. Имя контейнера внутри Deployment — `app`.

В выполненной работе первоначальная версия имела revision 1. После просмотра истории выполнен откат:

```bash
kubectl rollout undo deployment/pantyukhov-assistant --to-revision=1
kubectl rollout status deployment/pantyukhov-assistant --timeout=300s
kubectl get deployment pantyukhov-assistant -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
curl -fsS --max-time 20 http://192.168.2.118:30037/
```

Для нового цикла обновлений выбирайте revision по текущей истории: номер 1 не является универсальной «предыдущей версией». Значение `<none>` в CHANGE-CAUSE допустимо, если аннотация причины изменения не задавалась.

**Итоговое состояние лабораторной:** четыре готовые реплики, оба узла `Ready`, Deployment использует `sha-bcedafa`, приветствие восстановлено. Исходный код ветки содержит новое приветствие из `73c123f`; запущенная версия после rollback намеренно старше исходников. Манифест `app-deployment.yaml` также указывает на `sha-bcedafa`.

`kubectl set image` меняет Deployment в кластере и не редактирует файл в Git. Для сохранения следующей желаемой версии в репозитории тег нужно отдельно обновить в манифесте.

## Остановка worker и восстановление

На worker:

```bash
sudo systemctl stop k3s-agent
sudo systemctl is-active k3s-agent
```

Через 1–2 минуты на master:

```bash
kubectl get nodes -o wide
kubectl get pods -o wide
```

В работе worker перешёл в `NotReady`, master оставался `Ready`. Поды на worker ещё отображались `Running 1/1`: после остановки агента состояние в API может отражать последние сведения. Немедленная миграция подов и доступность API приложения во время этой паузы не были подтверждены.

Верните агент на worker:

```bash
sudo systemctl start k3s-agent
sudo systemctl is-active k3s-agent
```

На master дождитесь восстановления:

```bash
kubectl wait --for=condition=Ready node/pantyukhov-worker --timeout=180s
kubectl get nodes -o wide
kubectl get pods -o wide
curl -fsS --max-time 20 http://192.168.2.118:30037/health
```

Подтверждено восстановление двух узлов и здорового приложения с PostgreSQL и Redis. Кластер имеет один control plane, одну БД на локальном диске и один Redis; полной высокой доступности эта схема не обеспечивает.

## Продолжение работы после выключения компьютера

Запустите обе ВМ и проверьте их адреса. Из WSL2 подключитесь:

```bash
ssh artem@192.168.2.118
```

На master проверьте `sudo systemctl is-active k3s`, на worker — `sudo systemctl is-active k3s-agent`. Если службы остановлены, запустите соответствующую через `sudo systemctl start`. Затем на master:

```bash
export KUBECONFIG="$HOME/.kube/pantyukhov-lab6.yaml"
kubectl config set-context --current --namespace=pantyukhov-lab6
kubectl get nodes -o wide
kubectl get pods -o wide
kubectl get pvc
```

Повторно устанавливать k3s, создавать Secret или применять все манифесты для обычного запуска ВМ не требуется. При изменении DHCP-адресов сначала проверьте доступность API и соответствие адресов настройкам узлов.

Для диагностики используйте `kubectl describe pod <имя>`, `kubectl logs deployment/pantyukhov-assistant --tail=100`, события namespace, `sudo journalctl -u k3s -n 100 --no-pager` на master и аналогичную команду для `k3s-agent` на worker.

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
