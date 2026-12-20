# Прогрес

[ ] заплановано · [~] очікує перевірки · [x] прийнято

- [x] 1. MVP: app + worker, Docker, compose, Helm-чарт, метрики, JSON-логи, OTel-інструментація, тести.
- [ ] 2. Кластер: Ansible (VM, k3s), Terraform (namespace-и, Argo CD), Traefik, cert-manager з локальним CA, hosts-домени, структура gitops/ (app-of-apps, профілі).
- [ ] 3. CI/CD: GitHub Actions, ghcr.io, оновлення тега в gitops/, Argo CD deploy key для приватного репозиторію.
- [ ] 4. Дані: CloudNativePG, Redis, MinIO, секрети.
- [ ] 5. Спостережуваність: kube-prometheus-stack, ECK + Fluent Bit + Kibana, OTel Collector + Tempo, дашборди й алерти.
- [ ] 6. Повідомлення: Strimzi Kafka, топіки, інтеграція app -> Kafka -> worker, алерти на lag.
- [ ] 7. Безпека: Vault, Kyverno, NetworkPolicy, cosign, SBOM.
- [ ] 8. Надійність: Velero, тест відновлення, HPA/PDB, k6, інциденти з постмортемами.
- [ ] 9. Оформлення: README, діаграма, ADR, runbook-и, скріншоти.

## Дії людини

Дотримуватись порядку залежностей.

## Відомі проблеми та TODO

Підтвердити роботу на VM.
