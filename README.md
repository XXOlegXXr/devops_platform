# devops_platform

Навчальна production-style GitOps-платформа для магазину. WSL2 керує однією VM з k3s. Запис товару і події в outbox відбувається в одній транзакції PostgreSQL. Relay публікує подію в Kafka, worker зберігає результат з унікальним event ID. Повторна доставка не створює повторного результату.

```mermaid
flowchart LR
  CI[GitHub Actions] -->|scan, sign, SPDX| GHCR
  CI -->|PR digest + SHA| Git[Private Git]
  Git -->|read-only| Argo[Argo CD]
  TF[Terraform] --> Argo
  Ansible --> K[k3s]
  Argo -->|5 profiles| K
  GHCR --> API
  GHCR --> W[Worker]
  CA[cert-manager] --> T[Traefik]
  Browser -->|HTTPS /items| T --> API[FastAPI]
  API --> Redis
  API --> PG[(CNPG + outbox)]
  PG --> R[Relay] --> Kafka --> W --> PG
  Vault --> ESO --> API
  ESO --> W
  API --> OTel
  W --> OTel
  OTel --> Tempo --> Grafana
  API --> Prometheus --> Grafana
  Kafka --> Prometheus
  K --> FB[Fluent Bit] --> ES[Elasticsearch] --> Kibana
  PG --> Dump[Logical dump] --> Velero --> MinIO
```

## Запуск

Для першого локального запуску потрібні Docker Compose і Bash. Пароль у змінній діє в поточній сесії. Для вже створеного тому використовуйте попередній пароль за [інструкцією MVP](docs/MVP.md).

```bash
export POSTGRES_PASSWORD=$(openssl rand -hex 24)
docker compose up --build -d
docker compose ps -a
curl -fsS http://localhost:8000/ready
curl -fsS http://localhost:8000/items -H 'Content-Type: application/json' -d '{"name":"Tea","price":"12.50"}'
docker compose logs --tail=20 worker
docker compose down
```

Для VM почніть з [журналу і послідовності команд](docs/PROGRESS.md). Профілі вмикаються окремо. GHCR приватний. Dev автоматично синхронізується після злиття PR з digest і SHA чарту. Prod потребує environment review, окремого PR і ручного sync. Кластер ще не перевірено на VM.

## Локальні перевірки

Потрібні Python 3.12, системні PyYAML і jsonschema, Helm 3, Docker, yamllint і ansible-lint. Terraform 1.12.2 обов’язковий. Для інсталяції у .tools/tf додайте цей каталог до PATH. Чарти кешуються у .tools поза Git.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
terraform -chdir=infra/terraform init -backend=false -lockfile=readonly
python3 scripts/charts.py --fetch
POSTGRES_PASSWORD=$(openssl rand -hex 24) bash scripts/check.sh
```

## Навігація

- [Вимоги](docs/REQUIREMENTS.md), [етапи](docs/STAGES.md), [архітектурні рішення](docs/adr)
- [Доставка та відкат](docs/runbooks/ci.md), [профілі й RAM](docs/runbooks/profiles.md)
- [Ротація](docs/runbooks/rotation.md), [відновлення](docs/runbooks/restore.md), [інциденти](docs/runbooks/incidents.md), [k6](scripts/load.js)
- [Докази з лабораторії](docs/screenshots/README.md)

Один вузол і один диск обмежують доступність. Для аварійного відновлення після втрати VM потрібна незалежна зовнішня копія.
