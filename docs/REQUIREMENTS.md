# Вимоги до devops_platform

## Мета
Production-style GitOps-платформа в локальній лабораторії для портфоліо. Головне: автор розуміє й може пояснити кожен компонент.

## Середовище
- Windows 11, 16 ГБ ОЗП. WSL2 (Ubuntu, 2 ГБ) = пульт керування: git, helm, kubectl, ansible, terraform, docker, Codex.
- VM "oleg" у VMware: Ubuntu Server LTS, 10 ГБ, 4 vCPU, 80 ГБ, k3s. Хмари немає.
- Репозиторій у файловій системі WSL (~/platform), GitHub: XXOlegXXr/devops_platform.
- CI: GitHub Actions. Образи в ghcr.io (приватні, доступ read:packages). Argo CD сам читає Git (CI до кластера не має доступу).
- Локальні домени *.lab.local (запис у hosts на Windows -> IP VM). TLS: cert-manager із локальним CA / self-signed ClusterIssuer.

## Застосунок
- FastAPI: GET /health, GET /items, POST /items, GET /metrics (Prometheus).
- PostgreSQL (SQLAlchemy + Alembic), кеш GET /items у Redis на 30 с.
- Конфігурація тільки через змінні середовища. JSON-логи. Інструментація OpenTelemetry (трейси).
- Подія "item created" публікується в Kafka. Окремий сервіс worker (consumer) обробляє подію і пише результат (наприклад, лог або запис у БД).
- Тести pytest (мінімум 4). requirements.txt.

## Контейнери і Helm
- Dockerfile multi-stage, непривілейований користувач, HEALTHCHECK, без latest.
- docker-compose.yml для локальної перевірки (app, worker, postgres, redis, kafka або redpanda/для dev) + .env.example.
- Власний Helm-чарт charts/shop-app (app + worker): Deployment, Service, Ingress, ConfigMap, Secret-посилання, HPA, PDB, probes, resources, values.yaml, values-dev.yaml, values-prod.yaml.
- Чарти спільноти для інфраструктури; актуальність і умови використання чартів перевіряти перед вибором.
- Обов'язково: helm lint і helm template для кожного чарта.

## IaC
- Ansible: підготовка VM, hardening (SSH, UFW, fail2ban, оновлення), k3s із --tls-san.
- Terraform: namespace-и, Argo CD через helm_release. Дозволені fmt/validate/plan. Apply виконує людина.
- Середовища dev і prod = окремі namespace-и.

## CI/CD
- GitHub Actions: lint, pytest, gitleaks, Trivy, збірка, push у ghcr.io, PR з digest образу та SHA чарту в gitops/.
- Мінімальні permissions, сторонні actions за SHA, prod лише через environment із ручним підтвердженням.
- Пізніше бонус: еквівалент .gitlab-ci.yml.

## GitOps
- Argo CD, app-of-apps. dev auto-sync, prod manual. Відкат через git revert.
- Пам'ять керується профілями: core, data, observability, messaging, security. Кожен профіль окремий Application, який можна вимкнути (scale до 0). Усі ресурси з requests/limits.

## Дані й повідомлення
- PostgreSQL: CloudNativePG (один екземпляр + демо репліки). Redis.
- Kafka: Strimzi (KRaft, один брокер, малий heap), топіки й користувачі як код.
- MinIO як S3-сховище (для Velero).

## Спостережуваність
- kube-prometheus-stack: дашборди Grafana, алерти (под падає, диск, 5xx, lag Kafka), retention 2-3 дні.
- Логи: ECK (Elasticsearch один вузол, heap 1 ГБ, репліки 0) + Fluent Bit + Kibana.
- Трейси: OpenTelemetry Collector + Tempo (або Jaeger), у Grafana видно трейс "запит -> Kafka -> worker".

## Безпека
- Vault (HashiCorp) + інтеграція із Kubernetes (External Secrets або Vault Agent). Sealed Secrets допустимо для bootstrap.
- Kyverno: заборона latest, обов'язкові ліміти, заборона privileged.
- NetworkPolicy, мінімальний RBAC. Trivy, gitleaks, SBOM, підпис образів cosign.

## Надійність
- Velero (бекап у MinIO), тест відновлення БД, HPA, PDB.
- Навантажувальний тест k6.
- Мінімум 4 симульовані інциденти (забитий диск, падіння сервісу, зламаний конфіг, відмова БД або Kafka): для кожного runbook і постмортем.

## Документація
README з діаграмою архітектури та інструкцією, ADR, runbook-и, скріншоти Argo CD / Grafana / Kibana / трейсу. Без особистих IP у README. Формулювання "production-style", без перебільшень.

## Етапи (Codex виконує один етап за раз і зупиняється)
1. MVP: app + worker, Docker, compose, Helm-чарт, метрики, JSON-логи, OTel-інструментація, тести.
2. Кластер: Ansible (VM, k3s), Terraform (namespace-и, Argo CD), вбудований Traefik, cert-manager з локальним CA, hosts-домени, структура gitops/ (app-of-apps, профілі).
3. CI/CD: GitHub Actions, ghcr.io, PR з digest і SHA чарту в gitops/, Argo CD deploy key для приватного репозиторію.
4. Дані: CloudNativePG, Redis, MinIO, секрети.
5. Спостережуваність: kube-prometheus-stack, ECK + Fluent Bit + Kibana, OTel Collector + Tempo, дашборди й алерти.
6. Повідомлення: Strimzi Kafka, топіки, інтеграція app -> Kafka -> worker, алерти на lag.
7. Безпека: Vault, Kyverno, NetworkPolicy, cosign, SBOM.
8. Надійність: Velero, тест відновлення, HPA/PDB, k6, інциденти з постмортемами.
9. Оформлення: README, діаграма, ADR, runbook-и, скріншоти.
