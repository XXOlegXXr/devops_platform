# Перевірка ротації в dev

Виконувати під час вікна обслуговування з доступом до потрібних шляхів Vault. Зберегти попередню версію KV. Не виводити секрети. Kyverno реагує на UPDATE Secret, змінює анотацію шаблона й запускає rolling update. Затримка ESO до 15 хвилин. Перевіряти ресурси послідовно, не обертати всі секрети одночасно.

```bash
set -euo pipefail
kubectl -n dev get deploy -o custom-columns='NAME:.metadata.name,GEN:.metadata.generation'
openssl rand -hex 24 | tr -d '\n' | vault kv put lab/dev/db password=-
kubectl -n dev annotate externalsecret pg-login force-sync="$(date +%s)" --overwrite
kubectl -n dev get cluster.postgresql.cnpg.io shop -o jsonpath='{.status.managedRolesStatus}'
```

Дочекатися синхронізації managed role shop у CNPG. Обидва ESO читають один шлях незалежно, тому можливе коротке вікно відмови. Звірити логін через нове підключення в тестовому backup Job. Якщо Job завершується помилкою, спочатку перевірити стан CNPG та попередню версію KV. Не передавати пароль через shell arguments.

```bash
job="verify-login-$(date +%s)"
kubectl -n dev create job "$job" --from=cronjob/shop-backup
kubectl -n dev wait --for=condition=Complete "job/$job" --timeout=300s
kubectl -n dev annotate externalsecret shop-credentials force-sync="$(date +%s)" --overwrite
kubectl -n dev get secret shop-credentials -o jsonpath='{.metadata.resourceVersion}'
kubectl -n dev get deploy -o custom-columns='NAME:.metadata.name,GEN:.metadata.generation'
```

Після нового generation обох Deployment перевірити rollout. Окремо повторити для Redis.

```bash
kubectl -n dev rollout status deploy/shop-dev-app --timeout=300s
kubectl -n dev rollout status deploy/shop-dev-worker --timeout=300s
openssl rand -hex 24 | tr -d '\n' | vault kv put lab/dev/redis password=-
kubectl -n dev annotate externalsecret redis-login force-sync="$(date +%s)" --overwrite
kubectl -n dev get deployment redis shop-dev-app shop-dev-worker -w
# Ctrl+C після оновлення всіх трьох
kubectl -n dev exec deploy/redis -- redis-cli ping
kubectl -n dev exec deploy/redis -- env -u REDISCLI_AUTH redis-cli ping
```

Очікується PONG з автентифікацією і NOAUTH без неї. Для Kafka після планової зміни пароля Strimzi перевірити Ready нового KafkaUser і повторити перенесення SCRAM та CA до Vault з кроку 5 журналу тільки для dev. Зміна самого KafkaUser не синхронізує Vault. Перевірити нову generation і відновлення доставки.

```bash
kubectl -n dev rollout status deploy/shop-dev-worker --timeout=300s
curl -fsS --cacert .tools/lab.crt https://shop-dev.lab.local/items -H 'Content-Type: application/json' -d '{"name":"rotation","price":1}'
kubectl -n dev logs deploy/shop-dev-worker --tail=30
kubectl -n security logs deploy/kyverno-background-controller --tail=30
```

Якщо rollout не спрацював, не зараховувати тест. Перевірити RBAC, ExternalSecret та події policy. Після відновлення коректних значень аварійний запуск через `kubectl -n dev rollout restart deploy/shop-dev-app deploy/shop-dev-worker`. Ротацію prod погоджувати окремо.
