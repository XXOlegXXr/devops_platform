# Профілі й RAM

Root автоматично створює п’ять Application. Дочірні Application з’являються після ручного sync профілю. Для першого ввімкнення дотримуватись [порядку bootstrap](../PROGRESS.md). Після змін визначень дочірніх Application синхронізувати відповідний профіль повторно. Dev автоматично читає зміни чарту й images/dev.yaml, prod завжди ручний. Не видаляти Application каскадно. Усе нижче лише для виділеної лабораторії без навантаження. Не виконувати під час backup, міграції чи rotation.

## Core

Зупинити тільки shop. Argo, Traefik і cert-manager залишаються для керування. При нулі реплік HPA деактивується. Для prod виконувати після погодження і тільки якщо вже розгорнутий.

```bash
argocd app set shop-dev --sync-policy none
kubectl -n dev scale deploy/shop-dev-worker deploy/shop-dev-app --replicas=0
kubectl -n prod scale deploy/shop-prod-worker deploy/shop-prod-app --replicas=0
```

Запуск dev і окремо погоджений prod.

```bash
kubectl -n dev scale deploy/shop-dev-app deploy/shop-dev-worker --replicas=1
argocd app set shop-dev --sync-policy automated --self-heal
kubectl -n prod scale deploy/shop-prod-app deploy/shop-prod-worker --replicas=2
```

## Data

Для економії RAM під час трасування зупинити S3 і Velero. DaemonSet призупиняємо селектором, який не відповідає жодному вузлу.

```bash
argocd app set velero --sync-policy none
argocd app set minio --sync-policy none
kubectl -n velero scale deploy/velero --replicas=0
kubectl -n velero patch ds/node-agent --type merge -p '{"spec":{"template":{"spec":{"nodeSelector":{"lab-paused":"yes"}}}}}'
kubectl -n data scale deploy/minio --replicas=0
```

Для повної зупинки даних після shop, по одному namespace. CNPG має працювати для hibernation.

```bash
ns=dev
argocd app set "db-$ns" --sync-policy none
kubectl -n "$ns" annotate cluster.postgresql.cnpg.io shop cnpg.io/hibernation=on --overwrite
kubectl -n "$ns" scale deploy/redis --replicas=0
```

Відновлення. Для prod зберегти ручну політику. Якщо виконувалось лише вимкнення S3, пропустити перші три рядки.

```bash
kubectl -n "$ns" annotate cluster.postgresql.cnpg.io shop cnpg.io/hibernation-
kubectl -n "$ns" scale deploy/redis --replicas=1
if [ "$ns" = dev ]; then argocd app set db-dev --sync-policy automated --self-heal; fi
kubectl -n velero patch ds/node-agent --type merge -p '{"spec":{"template":{"spec":{"nodeSelector":{"lab-paused":null}}}}}'
for app in minio velero; do argocd app set "$app" --sync-policy automated --self-heal; argocd app sync "$app"; done
```

## Messaging

Зупинити worker і записи API. Не змінювати кількість controller у KRaft. Зупинка оператора та видалення тільки pod брокера зберігає KafkaNodePool і PVC. Перевірити наявність Bound PVC до видалення. Не виконувати для ephemeral storage.

```bash
argocd app set shop-dev --sync-policy none
kubectl -n dev scale deploy/shop-dev-worker --replicas=0
argocd app set strimzi --sync-policy none
kubectl -n messaging get pvc
kubectl -n messaging scale deploy --all --replicas=0
kubectl -n messaging wait --for=delete pod -l name=strimzi-cluster-operator --timeout=180s
kubectl -n messaging delete pod lab-single-0
```

Запуск. Оператор відновлює broker та entity operator з CR.

```bash
kubectl -n messaging scale deploy --all --replicas=1
argocd app set strimzi --sync-policy automated --self-heal
kubectl -n messaging wait kafka/lab --for=condition=Ready --timeout=600s
kubectl -n dev scale deploy/shop-dev-worker --replicas=1
argocd app set shop-dev --sync-policy automated --self-heal
```

## Observability

Для логів зупинити метрики й траси. За потреби додати fluent до списку DaemonSet. Перевірити імена через get, виконати тільки для встановлених компонентів.

```bash
kubectl -n observability get deploy,sts,ds
for app in metrics tempo otel; do argocd app set "$app" --sync-policy none; done
kubectl -n observability scale deploy,sts -l app.kubernetes.io/instance=metrics --replicas=0
kubectl -n observability scale deploy,sts -l app.kubernetes.io/instance=tempo --replicas=0
kubectl -n observability scale deploy,sts -l app.kubernetes.io/instance=otel --replicas=0
kubectl -n observability scale sts -l app.kubernetes.io/name=prometheus --replicas=0
kubectl -n observability patch ds/metrics-prometheus-node-exporter --type merge -p '{"spec":{"template":{"spec":{"nodeSelector":{"lab-paused":"yes"}}}}}'
```

Після демо логів зупинити Fluent Bit і ECK manager перед зміною створених ним ресурсів. Залишити PVC.

```bash
kubectl -n observability patch ds/fluent-fluent-bit --type merge -p '{"spec":{"template":{"spec":{"nodeSelector":{"lab-paused":"yes"}}}}}'
argocd app set elastic --sync-policy none
kubectl -n observability scale sts/elastic-operator --replicas=0
kubectl -n observability scale sts/lab-es-single deploy/lab-kb --replicas=0
```

Для повторного запуску вибрати одну групу. Не застосовувати обидві одразу без запасу RAM.

```bash
# метрики й трейси
kubectl -n observability patch ds/metrics-prometheus-node-exporter --type merge -p '{"spec":{"template":{"spec":{"nodeSelector":{"lab-paused":null}}}}}'
for app in metrics tempo otel; do argocd app set "$app" --sync-policy automated --self-heal; argocd app sync "$app"; done
# або логи
kubectl -n observability scale sts/elastic-operator --replicas=1
argocd app set elastic --sync-policy automated --self-heal
kubectl -n observability patch ds/fluent-fluent-bit --type merge -p '{"spec":{"template":{"spec":{"nodeSelector":{"lab-paused":null}}}}}'
```

## Security

Вимикати останнім під час обслуговування. При недоступності admission webhook створення pod може блокуватись. Залишити admission і ESO активними на працюючому вузлі. Спочатку пересвідчитись у наявності ключів unseal. Під час паузи ESO не оновлюватиме значення.

```bash
argocd app set vault --sync-policy none
kubectl -n security scale sts/vault --replicas=0
# відновлення
kubectl -n security scale sts/vault --replicas=1
argocd app set vault --sync-policy automated --self-heal
kubectl -n security exec -it vault-0 -- vault operator unseal
kubectl -n security exec -it vault-0 -- vault operator unseal
kubectl get externalsecrets -A
```

Після кожної зміни перевірити `kubectl top nodes`, `kubectl top pods -A` і `argocd app list`. Відновити sync профілю лише після завершення ручних пауз, інакше він може повернути політику self-heal.
