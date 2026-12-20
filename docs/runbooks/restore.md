# Резервне копіювання та відновлення

Цілі лабораторії — RPO 24 години від успішного логічного дампа, RTO 60 хвилин для відновлення однієї БД на справній VM. Для повної втрати VM потрібна незалежна копія і час побудови нового кластера. Цілі ще не виміряні. CronJob shop-backup о 01:00 UTC атомарно замінює архів після pg_restore --list. Velero о 02:00 зберігає метадані, о 03:00 копіює лише pod і PVC з backup-scope=shop-dump через node-agent до MinIO на 7 днів. При невдалому CronJob може копіюватись старий дамп. Перевіряти час completed, стан Job, Backup і PodVolumeBackup щодня. Диск PVC має вмістити два дампи одночасно. Лише dev входить у план, не запускати prod із реальними даними.

## S3 і права

Потрібні MinIO Client mc, Vault CLI, Velero CLI 1.18.2. Спочатку звірити, що MinIO і Velero активні. В окремій сесії тримати `kubectl -n data port-forward svc/minio 9000:9000`. Конфіг mc у тимчасовому RAM-диску. Аргументи mc можуть бути видимі іншим процесам локального користувача. Виконувати на приватному пульті. Створювати користувача один раз.

```bash
set -euo pipefail
umask 077
export MC_CONFIG_DIR=$(mktemp -d /dev/shm/mc.XXXXXX)
mkdir -p "$MC_CONFIG_DIR/certs/CAs"
cp .tools/lab.crt "$MC_CONFIG_DIR/certs/CAs/lab.crt"
export SSL_CERT_FILE=$PWD/.tools/lab.crt
mc alias set lab https://127.0.0.1:9000 "$(vault kv get -field=user lab/data/minio)" "$(vault kv get -field=password lab/data/minio)"
mc mb --ignore-existing lab/velero
mc admin user add lab "$(vault kv get -field=user lab/velero/s3)" "$(vault kv get -field=password lab/velero/s3)"
mc admin policy create lab backup /dev/stdin <<'JSON'
{"Version":"2012-10-17","Statement":[
  {"Effect":"Allow","Action":["s3:ListBucket","s3:GetBucketLocation","s3:ListBucketMultipartUploads"],"Resource":["arn:aws:s3:::velero"]},
  {"Effect":"Allow","Action":["s3:GetObject","s3:PutObject","s3:DeleteObject","s3:AbortMultipartUpload","s3:ListMultipartUploadParts"],"Resource":["arn:aws:s3:::velero/*"]}
]}
JSON
mc admin policy attach lab backup --user "$(vault kv get -field=user lab/velero/s3)"
mc alias remove lab
unset SSL_CERT_FILE
velero backup-location get
velero schedule get
kubectl auth can-i create clusterrolebindings --as=system:serviceaccount:velero:velero
```

Очікується Available і відповідь no для останньої команди. Відмова can-i повертає ненульовий код. Для старої інсталяції перевірити залишковий binding і Job оновлення CRD. Якщо binding velero-server справді посилається на cluster-admin та SA velero, після review видалити його через `kubectl delete clusterrolebinding velero-server`. Автоматичний prune вимкнено. На чистому встановленні такого binding немає. Перевірити логи сервера і node-agent. При Forbidden додавати лише підтверджені операції. Відновлення дозволено в попередньо створений namespace check.

## Вправа на dev

Перед стартом у check не повинно бути pod/shop-dump і PVC shop-dump. Під час тесту не запускати другу копію CronJob. Перший блок моделює нічний запуск. У наступній вправі взяти реальний backup з velero backup get, який включає створений маркер.

```bash
set -euo pipefail
id=$(date +%s)
kubectl -n check get pods,pvc
curl -fsS --cacert .tools/lab.crt https://shop-dev.lab.local/items -H 'Content-Type: application/json' -d "{\"name\":\"drill-$id\",\"price\":1}"
kubectl -n dev create job "dump-$id" --from=cronjob/shop-backup
kubectl -n dev wait --for=condition=Complete job/dump-$id --timeout=1800s
kubectl -n dev exec shop-dump -- cat /dump/completed
velero backup create "db-$id" --from-schedule velero-dev-dump --wait
velero backup describe "db-$id" --details
kubectl -n velero get podvolumebackups -l velero.io/backup-name=db-$id
```

Перевірити фактичне ім’я schedule через velero schedule get і статус Completed для обох частин. Порожній список PodVolumeBackup є помилкою. Відновлення виконувати в тому ж Bash. Для ізоляції даних використовується окрема БД на dev primary. Не перезаписувати shop.

```bash
started=$(date +%s)
pg=$(kubectl -n dev get cluster.postgresql.cnpg.io shop -o jsonpath='{.status.currentPrimary}')
velero restore create "check-$id" --from-backup "db-$id" --namespace-mappings dev:check --exclude-resources persistentvolumes --wait
velero restore describe "check-$id" --details
kubectl -n check wait --for=condition=Ready pod/shop-dump --timeout=300s
kubectl -n check exec shop-dump -- cat /dump/completed
kubectl -n dev exec "$pg" -c postgres -- createdb "check_$id"
kubectl -n check exec shop-dump -- cat /dump/shop.dump | kubectl -n dev exec -i "$pg" -c postgres -- pg_restore --exit-on-error --no-owner -d "check_$id"
test "$(kubectl -n dev exec "$pg" -c postgres -- psql -At -d "check_$id" -c "select count(*) from items where name='drill-$id'")" = 1
echo "RTO seconds $(( $(date +%s) - started ))"
```

## Копія за межами VM

На WSL підключити окремий **зашифрований** диск до /mnt/lab-backup. Не зберігати дамп у репозиторії. Після успішного тесту і далі щодня після CronJob запускати у WSL. Ручна копія не гарантує RPO для втрати VM, доки її не автоматизовано на незалежному хості.

```bash
set -euo pipefail
umask 077
mountpoint -q /mnt/lab-backup
dest=/mnt/lab-backup/shop-$(date -u +%Y%m%dT%H%M%SZ).dump
kubectl -n dev exec shop-dump -- cat /dump/shop.dump > "$dest.part"
kubectl -n dev exec -i shop-dump -- pg_restore --list < "$dest.part" >/dev/null
mv "$dest.part" "$dest"
sha256sum "$dest" > "$dest.sha256"
sha256sum -c "$dest.sha256"
```

Після фіксації доказів видалити лише тестові копії.

```bash
kubectl -n dev exec "$pg" -c postgres -- dropdb "check_$id"
kubectl -n check delete pod shop-dump
kubectl -n check delete pvc shop-dump
```
