# Вправи тільки на dev

Зупинити навантаження. Зберегти час UTC, події, графіки й логи без токенів. Для змін Deployment тимчасово вимкнути self-heal і відновити його навіть після помилки. Виконувати блоки по одному в Bash.

```bash
kubectl -n dev get events --sort-by=.lastTimestamp
kubectl -n dev get deploy,hpa,pdb
argocd app set shop-dev --sync-policy none
```

## 1. Диск

Перевірити правило DiskFull через тестовий вираз у Prometheus `vector(0.10) < 0.15`. Для ENOSPC обмежити файлову систему окремого контейнера. Реальний диск вузла не заповнювати.

```bash
kubectl -n dev run disk-drill --image=busybox:1.37.0 --restart=Never --overrides='{"spec":{"containers":[{"name":"disk-drill","image":"busybox:1.37.0","command":["sh","-c","dd if=/dev/zero of=/scratch/blob bs=1M count=4"],"volumeMounts":[{"name":"ram","mountPath":"/scratch"}],"resources":{"requests":{"cpu":"10m","memory":"8Mi"},"limits":{"cpu":"100m","memory":"32Mi"}}}],"volumes":[{"name":"ram","emptyDir":{"medium":"Memory","sizeLimit":"2Mi"}}]}}'
kubectl -n dev logs disk-drill
kubectl -n dev delete pod disk-drill
```

Постмортем (гіпотеза). tmpfs вичерпано, запис зупинився. Видалення pod звільняє місце. Слідкувати за квотами PVC. Вправа не перевіряє реальне спрацювання node-exporter.

## 2. Падіння API

```bash
kubectl -n dev delete pod -l app.kubernetes.io/component=app
kubectl -n dev rollout status deploy/shop-dev-app --timeout=180s
curl -fsS --cacert .tools/lab.crt https://shop-dev.lab.local/items
```

Постмортем (гіпотеза). Одна репліка дає короткий розрив до Ready нового pod. ReplicaSet відновлює сервіс. PDB не захищає від прямого видалення. Для вищої доступності потрібні додаткові вузли.

## 3. Зламаний конфіг

```bash
kubectl -n dev set env deployment/shop-dev-app DATABASE_URL=invalid
kubectl -n dev get pods
kubectl -n dev rollout undo deployment/shop-dev-app
kubectl -n dev rollout status deployment/shop-dev-app
```

Постмортем (гіпотеза). Новий pod не проходить старт, попередній продовжує обслуговування. Відновити ревізію, додати тест валідації URL перед випуском.

## 4. Kafka недоступна

```bash
kubectl -n dev set env deployment/shop-dev-worker KAFKA_BOOTSTRAP_SERVERS=unavailable.invalid:9093
kubectl -n dev get pods
kubectl -n dev rollout undo deployment/shop-dev-worker
kubectl -n dev rollout status deployment/shop-dev-worker
argocd app set shop-dev --sync-policy automated --self-heal
argocd app sync shop-dev
kubectl -n dev logs deployment/shop-dev-worker --tail=20
```

Постмортем (гіпотеза). Новий споживач не підключається до bootstrap. Перевірити KafkaLag і відновлення poll. Стара репліка може не допустити росту lag. Додати перевірку DNS перед rollout.

Для кожної вправи після виконання записати фактичні початок, виявлення, кінець, вплив, причину, результат перевірки, власника і строк наступної дії.
