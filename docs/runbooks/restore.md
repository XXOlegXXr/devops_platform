# Перевірка Velero в лабораторії

У WSL потрібні mc, velero CLI v1.18.0 і доступ Vault з PROGRESS. В окремій сесії тримати `kubectl -n data port-forward svc/minio 9000:9000`. Виділити користувачу тільки bucket velero. Використати тимчасовий каталог mc в RAM, не вмикати shell trace. Реквізити mc можуть короткочасно бути видимі локальному адміністратору.

```bash
set -euo pipefail
export MC_CONFIG_DIR=$(mktemp -d /dev/shm/mc.XXXXXX)
mc alias set lab http://127.0.0.1:9000 "$(vault kv get -field=user lab/data/minio)" "$(vault kv get -field=password lab/data/minio)"
mc mb --ignore-existing lab/velero
mc admin user add lab "$(vault kv get -field=user lab/velero/s3)" "$(vault kv get -field=password lab/velero/s3)"
mc admin policy create lab backup /dev/stdin <<'JSON'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["s3:*"],"Resource":["arn:aws:s3:::velero","arn:aws:s3:::velero/*"]}]}
JSON
mc admin policy attach lab backup --user "$(vault kv get -field=user lab/velero/s3)"
mc alias remove lab
velero backup-location get
```

Дочекатись Available. Перший тест виконати без паралельних записів. Дані дампа чутливі. Переконатись, що namespace drill вільний. Виконувати в одному Bash.

```bash
kubectl create namespace drill
kubectl -n drill apply -f infra/restore/dump.yaml
kubectl -n drill wait --for=condition=Ready pod/shop-dump --timeout=180s
pg=$(kubectl -n dev get cluster.postgresql.cnpg.io shop -o jsonpath='{.status.currentPrimary}')
id=$(date +%s)
curl -fsS --cacert .tools/lab.crt https://shop-dev.lab.local/items -H 'Content-Type: application/json' -d "{\"name\":\"drill-$id\",\"price\":1}"
kubectl -n dev exec "$pg" -c postgres -- pg_dump -Fc shop | kubectl -n drill exec -i shop-dump -- sh -c 'cat >/dump/shop.dump'
velero backup create "db-$id" --include-namespaces drill --snapshot-volumes=false --wait
velero backup describe "db-$id" --details
kubectl -n velero get podvolumebackups -l velero.io/backup-name=db-$id
```

Продовжувати лише після Completed для backup і PodVolumeBackup. Відновити динамічний PVC без старого PV. Перевірити маркер через SQL.

```bash
velero restore create "check-$id" --from-backup "db-$id" --namespace-mappings drill:check-$id --exclude-resources persistentvolumes --wait
kubectl -n "check-$id" wait --for=condition=Ready pod/shop-dump --timeout=300s
kubectl -n dev exec "$pg" -c postgres -- createdb "check_$id"
kubectl -n "check-$id" exec shop-dump -- cat /dump/shop.dump | kubectl -n dev exec -i "$pg" -c postgres -- pg_restore --exit-on-error --no-owner -d "check_$id"
test "$(kubectl -n dev exec "$pg" -c postgres -- psql -At -d "check_$id" -c "select count(*) from items where name='drill-$id'")" = 1
```

Після фіксації тривалості й результату видалити тільки тестові копії. Маркер залишається в dev.

```bash
kubectl -n dev exec "$pg" -c postgres -- dropdb "check_$id"
kubectl delete namespace drill "check-$id"
```
