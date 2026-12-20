# План платформи

Спільний критерій для кожного етапу — pytest, helm lint/template обох середовищ і всіх доданих чартів, yamllint, ansible-lint, terraform fmt/validate, docker build та compose config. Фіксуємо версії, requests/limits, ADR і витрати RAM профілів у межах 10 ГБ. Пропуск перевірки залишає етап відкритим.

## 1. MVP: app + worker, Docker, compose, Helm-чарт, метрики, JSON-логи, OTel-інструментація, тести.

Приймання — Compose повертає 200, worker обробляє подію.

Дії людини — Запустити Compose.

## 2. Кластер: Ansible (VM, k3s), Terraform (namespace-и, Argo CD), Traefik, cert-manager з локальним CA, hosts-домени, структура gitops/ (app-of-apps, профілі).

Приймання — Node Ready, Argo Healthy, сертифікат Ready.

Дії людини — Підготувати ключі, VM, DNS і CA.

## 3. CI/CD: GitHub Actions, ghcr.io, PR з digest і SHA чарту в gitops/, Argo CD deploy key для приватного репозиторію.

Приймання — PR проходить скани, dev отримує SHA, prod чекає дозволу.

Дії людини — Налаштувати GitHub і погодити prod.

## 4. Дані: CloudNativePG, Redis, MinIO, секрети.

Приймання — SQL і кеш працюють, S3 доступний.

Дії людини — Створити секрети та перевірити PVC.

## 5. Спостережуваність: kube-prometheus-stack, ECK + Fluent Bit + Kibana, OTel Collector + Tempo, дашборди й алерти.

Приймання — У Grafana є метрики і трейс, у Kibana JSON.

Дії людини — Згенерувати запити й перевірити UI.

## 6. Повідомлення: Strimzi Kafka, топіки, інтеграція app -> Kafka -> worker, алерти на lag.

Приймання — Повідомлення оброблене, lag повертається до нуля.

Дії людини — Перевірити групу споживачів.

## 7. Безпека: Vault, Kyverno, NetworkPolicy, cosign, SBOM.

Приймання — Політика блокує privileged, підпис валідний, Secret синхронізовано.

Дії людини — Ініціалізувати Vault і перевірити політики.

## 8. Надійність: Velero, тест відновлення, HPA/PDB, k6, інциденти з постмортемами.

Приймання — Restore повертає контрольний запис, k6 проходить пороги.

Дії людини — Виконати вправи на dev.

## 9. Оформлення: README, діаграма, ADR, runbook-и, скріншоти.

Приймання — Усі посилання і знімки перевірено.

Дії людини — Додати докази з лабораторії.
