# Прогрес

[ ] заплановано · [~] реалізовано локально, очікує перевірки · [x] прийнято

| Етап | Статус | Реалізація та межа перевірки |
|---|---|---|
|1|[x]|MVP за повідомленням власника вже злитий. Локальна база platform-build — cf2fa2b.|
|2|[~]|Роль node, namespace і LimitRange, Argo, Traefik, CA, п’ять Application. Terraform validate пройдено, потрібна VM.|
|3|[~]|PR, скани, GHCR, приватний digest і SHA чарту, approval prod. Потрібні GitHub та ключ.|
|4|[~]|CNPG, Redis, локальний образ MinIO, PVC. Перевірити реплікацію та bucket.|
|5|[~]|Prometheus, Grafana, ECK, Fluent Bit, OTLP/Tempo. Перевірити індекс, метрики й трейс.|
|6|[~]|KRaft, KafkaUser/Topic, SCRAM TLS, exporter. Перевірити outbox і lag.|
|7|[~]|Vault + ESO, NetworkPolicy, Kyverno, SBOM і cosign. Перевірити admission та підпис.|
|8|[~]|Velero, restore, k6, HPA/PDB, чотири сценарії. Фактичні постмортеми після вправ.|
|9|[~]|README, діаграма, ADR, інструкції. Потрібні чотири знімки.|

## Локальні перевірки

Після рев’ю 97f3fd5 повторно пройшли Terraform 1.12.2 init -backend=false -lockfile=readonly, fmt -check і validate, pytest 27/27, 4 тести GitOps, ansible-lint, yamllint, обидві Docker-збірки, Compose config, helm lint/template для обох середовищ і 13 зовнішніх чартів. Рендер Grafana відтворюється двічі без різниці. Перевірено 119 об’єктів через JSON Schema з CRD чартів, включно з Application й AppProject. Це не перевірка admission API, CEL або стандартних типів Kubernetes. HelmChartConfig постачається k3s і потребує окремої перевірки. Pod та CronJob перевіряються разом з контролерами. Test hooks Grafana і Fluent Bit вимкнено, для Vault застосовано skipTests як в Argo, так і при локальному рендері. Сканери CI, підпис, негативна перевірка та вимір RAM очікують людини.

### Історія першого прогону до рев’ю

| Етап | pytest | Зовнішні helm lint/template | Інші |
|---|---:|---:|---|
|2|26|2|OK|
|3|26|2|OK|
|4|26|3|OK|
|5|26|8|OK|
|6|27|9|OK|
|7|27|12|OK|
|8|27|13|OK|
|9|27|13|OK|

Інші — shop-app dev/prod lint і template, yamllint конфігурацій, ansible-lint offline, Docker build застосунку і Compose config з WSL override. Окрема збірка MinIO почалась після етапу 4, завершилась успішно і повторювалась з етапу 7. З етапу 8 перевіряємо також CPU/RAM контейнерів і init у Deployment, Job, DaemonSet і StatefulSet зовнішніх чартів. Для ресурсів операторів та sidecar діють специфікації CR і LimitRange. Попередження про застарілий API Starlette та DSA в оточенні Ansible. У першому прогоні Terraform був відсутній. Цю прогалину закрито повторною перевіркою. Окремий ansible-playbook навіть для syntax-check виключено умовою прогону. Compose up, CI та кластерні тести не виконувались.

## Дії людини

Команди призначені власнику. Виконувати з кореня репозиторію в Bash WSL, блоки з port-forward залишати в окремих терміналах з тим самим KUBECONFIG. Не вмикати set -x. Не зберігати токени, реальний inventory чи приватні ключі в Git. Перед початком змінити розкритий пароль з консолі VM, перевірити відбиток хоста та ключовий доступ. Потрібен sudo без пароля для підготовки VM. Не продовжувати після помилки.

### 1. Підготувати випуск

Для нового WSL підготувати інструменти з README, Terraform 1.12.2, Python 3.12 з PyYAML і jsonschema, gh, jq, Vault CLI, Argo CD CLI, kubectl і Docker. Зберегти зовнішню копію стану VM перед зміною конфігурації. Цей шлях розрахований на чисте встановлення. Якщо Argo вже запущений, не застосовувати закритий default до перенесення Application. Спершу створити дозволені AppProject, перенести дочірні Application і root та перевірити, що `argocd app list --project default` порожній. Для існуючого об’єкта default узгодити Helm ownership до terraform apply.

Дотриматись [умов GitHub](runbooks/ci.md) до merge. Перевірити різницю з віддаленою main, особливо якщо етап 1 злитий squash. Після рев’ю злити PR через merge commit. Зберегти GHCR приватним. PR першого dev-релізу залишити відкритим до кроку 6.

```bash
git fetch origin
git diff --stat origin/main platform-build
git push -u origin platform-build
gh pr create --base main --head platform-build --title '2–9 Build lab platform' --body 'Review GitOps and approval settings before merge'
# після merge платформи, до merge dev promotion
git switch main
git pull --ff-only
gh run list --workflow delivery.yaml --limit 5
mkdir -p .tools
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
export PATH="$PWD/.tools/tf:$PATH"
terraform -chdir=infra/terraform init -backend=false -lockfile=readonly
python3 scripts/charts.py --fetch
POSTGRES_PASSWORD=$(openssl rand -hex 24) bash scripts/check.sh
```

### 2. Підготувати VM

Ввести приватну адресу VM при запиті. Звірити fingerprint з VMware перед першим з’єднанням. Початковий публічний ключ має бути в authorized_keys користувача oleg через консоль VM. Якщо ключа немає, створити його через `ssh-keygen -t ed25519 -f ~/.ssh/lab`. Залишити відкритою консоль на час зміни UFW. Не змішувати ключ VM з ключем GitHub.

```bash
umask 077
read -rp 'VM IP > ' VM_IP
key=$HOME/.ssh/lab
remote="oleg@$VM_IP"
ssh -o PreferredAuthentications=publickey -o IdentitiesOnly=yes -i "$key" "$remote" 'sudo -n true'
sed -e "s/<VM_IP>/$VM_IP/" -e 's/<SSH_USER>/oleg/' -e "s|<KEY_PATH>|$key|" infra/ansible/inventory.ini.example > infra/ansible/inventory.ini
ansible-playbook -i infra/ansible/inventory.ini infra/ansible/site.yml
mkdir -p ~/.kube
export KUBECONFIG=$HOME/.kube/lab
ssh -o PreferredAuthentications=publickey -i "$key" "$remote" 'sudo -n cat /etc/rancher/k3s/k3s.yaml' | sed "s/127.0.0.1/$VM_IP/g" > "$KUBECONFIG"
chmod 600 "$KUBECONFIG"
kubectl get nodes -o wide
docker save lab/minio:2025-10-15 | ssh -o PreferredAuthentications=publickey -i "$key" "$remote" 'sudo -n k3s ctr images import -'
printf '%s shop-dev.lab.local shop-prod.lab.local\n' "$VM_IP" | sudo tee -a /etc/hosts
```

У PowerShell адміністратора один раз додати імена Windows.

```powershell
$vmAddress = Read-Host 'VM IP'
Add-Content -Path "$env:windir\System32\drivers\etc\hosts" -Value "`n$vmAddress shop-dev.lab.local shop-prod.lab.local"
```

### 3. Terraform, Argo і CA

Встановити Terraform 1.12.2 у WSL. Звірити провайдери з уже закоміченим .terraform.lock.hcl і переглянути план. State містить чутливі дані. Використати приватний зашифрований диск.

```bash
terraform -chdir=infra/terraform init -lockfile=readonly
terraform -chdir=infra/terraform fmt -check
terraform -chdir=infra/terraform validate
terraform -chdir=infra/terraform plan -out="$PWD/.tools/lab.plan"
terraform -chdir=infra/terraform apply "$PWD/.tools/lab.plan"
ssh-keygen -t ed25519 -f ~/.ssh/argo-lab -N '' -C argo-lab-readonly
gh repo deploy-key add ~/.ssh/argo-lab.pub --title argo-lab-readonly
kubectl -n argocd port-forward svc/argocd-server 8443:443
```

Вхід тільки через localhost до початкового TLS Argo. Не передавати пароль аргументом. Скопіювати його з першої команди в інтерактивний запит і замінити після входу.

```bash
argocd admin initial-password -n argocd
argocd login localhost:8443 --username admin --insecure
argocd account update-password
argocd repo add git@github.com:XXOlegXXr/devops_platform.git --ssh-private-key-path ~/.ssh/argo-lab
kubectl apply -f gitops/root.yaml
argocd app wait platform --sync --timeout 180
argocd app wait core --sync --timeout 300
kubectl -n cert-manager wait deploy/cert-manager-webhook --for=condition=Available --timeout=180s
argocd app get network --refresh
kubectl wait clusterissuer/lab-ca --for=condition=Ready --timeout=180s
kubectl -n cert-manager get secret lab-root -o jsonpath='{.data.tls\.crt}' | base64 -d > .tools/lab.crt
openssl x509 -in .tools/lab.crt -noout -fingerprint -sha256
for ns in dev prod data observability velero security; do
  kubectl -n "$ns" create configmap vault-ca --from-file=ca.crt=.tools/lab.crt --dry-run=client -o yaml | kubectl apply -f -
done
```

Команди wait потребують вже створеного об’єкта. Якщо отримано NotFound, перевірити `argocd app list` і повторити після sync. За потреби довіри у Windows після звірки відбитка виконати у WSL `certutil.exe -user -addstore Root "$(wslpath -w "$PWD/.tools/lab.crt")"`. Це додає довіру всім сертифікатам цього CA.

### 4. Vault, ESO і політики

```bash
argocd app sync security
kubectl -n security get pods,certificate
kubectl -n security port-forward pod/vault-0 8200:8200
```

Запустити init лише один раз. Розподілити три частки між довіреними сховищами поза репозиторієм. Для unseal ввести дві різні частки. Після рестарту повторити unseal. Увійти інтерактивно початковим токеном і тримати його лише в пам’яті сесії. CLI Vault має бути встановлено у WSL.

```bash
export VAULT_ADDR=https://127.0.0.1:8200 VAULT_CACERT="$PWD/.tools/lab.crt"
vault operator init -key-shares=3 -key-threshold=2
vault operator unseal
vault operator unseal
read -rsp 'Vault token > ' VAULT_TOKEN
export VAULT_TOKEN
vault secrets enable -path=lab kv-v2
vault auth enable kubernetes
vault write auth/kubernetes/config kubernetes_host=https://kubernetes.default.svc:443
for ns in dev prod data observability velero security; do
  printf 'path "lab/data/%s/*" { capabilities = ["read"] }\n' "$ns" | vault policy write "read-$ns" -
  vault write "auth/kubernetes/role/$ns" bound_service_account_names=vault-reader bound_service_account_namespaces="$ns" audience=vault policies="read-$ns" ttl=15m
done
for ns in dev prod; do
  openssl rand -hex 24 | tr -d '\n' | vault kv put "lab/$ns/db" password=-
  openssl rand -hex 24 | tr -d '\n' | vault kv put "lab/$ns/redis" password=-
done
openssl rand -hex 24 | tr -d '\n' | vault kv put lab/data/minio user=labadmin password=-
openssl rand -hex 24 | tr -d '\n' | vault kv put lab/velero/s3 user=backupsvc password=-
openssl rand -hex 24 | tr -d '\n' | vault kv put lab/observability/elastic password=-
openssl rand -hex 24 | tr -d '\n' | vault kv put lab/observability/grafana password=-
read -rp 'GHCR reader username > ' reader
read -rsp 'GHCR read:packages token > ' package_token
for ns in dev prod security; do
  printf %s "$package_token" | vault kv put "lab/$ns/registry" username="$reader" token=-
  kubectl -n "$ns" annotate externalsecret ghcr-read force-sync="$(date +%s)" --overwrite
  kubectl -n "$ns" wait externalsecret/ghcr-read --for=condition=Ready --timeout=180s
done
unset package_token
kubectl get secretstores,externalsecrets -A
kubectl get clusterpolicy
kubectl -n dev run rejected --image=busybox:latest --dry-run=server
kubectl -n dev run rejected --image=busybox:1.37.0 --overrides='{"spec":{"containers":[{"name":"rejected","image":"busybox:1.37.0","securityContext":{"privileged":true}}]}}' --dry-run=server
```

Останні дві проби мають отримати відмову Kyverno. Не перезаписувати вже створені секрети при повторному запуску. До кроку 5 очікується відсутність kafka-client. Якщо webhook ще не готовий, повторити sync controls. Для подальшої адміністрації налаштувати окрему обмежену роль Vault, відкликати bootstrap-токен після перевірки нового доступу.

### 5. Дані та Kafka

```bash
argocd app sync data
argocd app sync messaging
kubectl -n dev get clusters.postgresql.cnpg.io,pvc,pods
kubectl -n messaging wait kafka/lab --for=condition=Ready --timeout=600s
kubectl -n messaging get kafkatopic,kafkauser
for ns in dev prod; do
  kubectl -n messaging wait "kafkauser/shop-$ns" --for=condition=Ready --timeout=180s
  kubectl -n messaging get secret "shop-$ns" lab-cluster-ca-cert -o json |
    jq -e '(.items | map(.data) | add) | {password:(.password|@base64d),ca:(.["ca.crt"]|@base64d)}' |
    vault kv put "lab/$ns/kafka" -
  kubectl -n "$ns" annotate externalsecret kafka-client force-sync="$(date +%s)" --overwrite
  kubectl -n "$ns" wait externalsecret/kafka-client --for=condition=Ready --timeout=180s
done
kubectl -n dev wait cluster.postgresql.cnpg.io/shop --for=condition=Ready --timeout=300s
kubectl -n dev get externalsecrets,pods
kubectl -n dev get resourcequota
kubectl get appprojects -n argocd
```

Для ротації SCRAM/CA повторити цикл після зміни Strimzi Secret. Перевірити автоматичне оновлення через [runbook ротації](runbooks/rotation.md). Для prod потрібне окреме погодження. Демонстрація репліки потребує додаткових 6 GiB диска. В dev після перевірки повернути одну копію.

```bash
argocd app set db-dev --sync-policy none
kubectl -n dev patch cluster.postgresql.cnpg.io shop --type merge -p '{"spec":{"instances":2}}'
kubectl -n dev get pods -l cnpg.io/cluster=shop -w
# Ctrl+C після готовності другої репліки
argocd app sync db-dev
argocd app set db-dev --sync-policy automated --self-heal
```

### 6. Застосунок і просування

Перевірити Ready для політик і секретів, після цього погодити перший [dev PR](runbooks/ci.md). Для локальної перевірки GHCR створити тимчасовий Docker config у RAM. Не публікувати пакет.

```bash
git pull --ff-only
export DOCKER_CONFIG=$(mktemp -d /dev/shm/docker.XXXXXX)
vault kv get -field=token lab/dev/registry | docker login ghcr.io --username "$(vault kv get -field=username lab/dev/registry)" --password-stdin
argocd app get core --hard-refresh
argocd app wait core --sync --timeout 300
argocd app wait shop-dev --health --timeout 300
kubectl -n dev get ingress,certificate,hpa,pdb
curl -fsS --cacert .tools/lab.crt https://shop-dev.lab.local/items -H 'Content-Type: application/json' -d '{"name":"demo","price":2}'
curl -fsS --cacert .tools/lab.crt https://shop-dev.lab.local/items
kubectl -n dev logs deploy/shop-dev-worker --tail=30
digest=$(python3 -c 'import yaml; print(yaml.safe_load(open("gitops/core/shop-dev.yaml"))["spec"]["source"]["helm"]["valuesObject"]["image"]["digest"])')
ref="ghcr.io/xxolegxxr/shop-app@$digest"
identity=https://github.com/XXOlegXXr/devops_platform/.github/workflows/delivery.yaml@refs/heads/main
issuer=https://token.actions.githubusercontent.com
cosign verify --certificate-identity "$identity" --certificate-oidc-issuer "$issuer" "$ref"
cosign verify-attestation --type spdxjson --certificate-identity "$identity" --certificate-oidc-issuer "$issuer" "$ref"
```

Для prod спочатку перевірити вільну RAM, вимкнути важкі демо, пройти [ручне погодження](runbooks/ci.md) і звірити SHA після promotion. До просування виконати [негативний admission-тест](runbooks/ci.md) і перевірити роль release. Перемкнути Argo CLI на release.

```bash
git pull --ff-only
python3 scripts/release.py check-prod
docker logout ghcr.io
unset DOCKER_CONFIG
argocd app sync db-prod
kubectl -n prod wait cluster.postgresql.cnpg.io/shop --for=condition=Ready --timeout=300s
argocd app get shop-prod --hard-refresh
argocd app sync shop-prod
argocd app wait shop-prod --health --timeout 300
curl -fsS --cacert .tools/lab.crt https://shop-prod.lab.local/items
```

[Відкат](runbooks/ci.md) теж проходить через promotion. Вимкнути prod за [інструкцією профілів](runbooks/profiles.md). Для адміністрування інших профілів повернутись до адміністративного контексту через `argocd login localhost:8443 --username admin --insecure`.

### 7. Метрики, трейси і логи

Спочатку без Elastic і prod. Для кожного port-forward потрібен окремий термінал. У Grafana вхід admin, використати пароль із Secret тільки в приватному терміналі. Повторити POST кроку 6. У Explore вибрати Tempo, виконати TraceQL `{ resource.service.name = "shop-dev-app" }` та розгорнути producer і consumer. У Prometheus перевірити Targets, Alerts і `kafka_consumergroup_lag`.

```bash
argocd app sync observability
kubectl top nodes
kubectl -n observability get pods,svc
kubectl -n observability get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d
kubectl -n observability port-forward svc/metrics-grafana 3000:80
kubectl -n observability port-forward svc/metrics-kube-prometheus-st-prometheus 9090:9090
```

Для логів спершу звільнити RAM за [профілями](runbooks/profiles.md). Створити шаблон до запуску Fluent Bit. Пароль elastic вводити інтерактивно при запиті curl. Використовувати localhost і перевірку CA.

```bash
argocd app sync logs
kubectl -n observability get elasticsearch,kibana
kubectl -n observability port-forward svc/lab-es-http 9200:9200
kubectl -n observability port-forward svc/lab-kb-http 5601:5601
kubectl -n observability get secret lab-es-http-certs-public -o jsonpath='{.data.ca\.crt}' | base64 -d > .tools/es.crt
kubectl -n observability get secret lab-es-elastic-user -o jsonpath='{.data.elastic}' | base64 -d
curl -fsS --noproxy '*' --cacert .tools/es.crt --resolve lab-es-http:9200:127.0.0.1 -u elastic -X PUT https://lab-es-http:9200/_index_template/shop -H 'Content-Type: application/json' -d '{"index_patterns":["shop-logs*"],"template":{"settings":{"number_of_replicas":0,"number_of_shards":1}}}'
argocd app sync fluent
kubectl -n observability logs ds/fluent-fluent-bit --tail=20
```

Звірити TLS Kibana з `kubectl -n observability get secret lab-kb-http-certs-public -o jsonpath='{.data.tls\.crt}' | base64 -d | openssl x509 -noout -fingerprint -sha256`. У Kibana Discover створити data view shop-logs* і повторити GET.

### 8. Надійність і докази

Виконати по черзі [створення bucket та restore з командами](runbooks/restore.md), тест нижче й [чотири вправи](runbooks/incidents.md). Перевірити тривалість restore, наявність маркера й метрики k6. Після використання початкового токена вийти з Vault.

```bash
unset VAULT_TOKEN
SSL_CERT_FILE="$PWD/.tools/lab.crt" k6 run scripts/load.js
kubectl -n dev get hpa,pdb
kubectl top pods -A --sort-by=memory
mkdir -p docs/screenshots
```

Зберегти знеособлені знімки у docs/screenshots під іменами argo.png, grafana.png, kibana.png, trace.png. Приховати IP, секрети і приватні ідентифікатори. Зафіксувати фактичні результати в журналі і постмортемах. Тільки після перевірки критеріїв STAGES змінити статуси на [x].

## RAM однієї VM

Оцінки GiB для планування, без вимірювання на вузлі. Requests і limits окремих контейнерів перевіряє scripts/charts.py, сума пікових limits перевищує 10 GiB. Перед запуском чергової групи перевіряти `kubectl top nodes` і `kubectl describe node`. Залишати щонайменше 1 GiB резерву.

| Частина | Орієнтир GiB |
|---|---:|
|Ubuntu, k3s, системні pod-и|1.5–2|
|core з dev, без prod|1.1–1.7|
|data з dev, MinIO, Velero|0.9–1.6|
|security|0.7–1.3|
|messaging|1.1–1.7|
|observability без логів|1.2–2.1|
|додатково Elastic, Kibana, Fluent Bit|2.5–3.3|
|додатково prod з БД|1.0–2.2|

Базова демонстрація dev з Kafka — 5.3–8.3 GiB з ОС. Трейси показувати з вимкненими MinIO, Velero і prod. Для логів також призупинити Kafka, worker і метрики. Не запускати всі профілі на піку. Виміри занести після прогріву за [матрицею і процедурою обслуговування](runbooks/profiles.md).

## Відомі проблеми та TODO

- Локальна origin/main під час старту вказувала на 214d338. Злиття етапу 1 прийнято зі слів власника. PR, push, реальні скріншоти, відновлення, інциденти й перевірка на VM залишені людині.
- [k3s v1.35.11+k3s1](https://github.com/k3s-io/k3s/releases/tag/v1.35.11%2Bk3s1) та 13 пакетів чартів закріплені. TODO перевірити availability/digest контейнерів операторів, PostgreSQL, Elastic, CLI та сканерів перед розгортанням. Версія Traefik прив’язана до k3s. Перевірити CRD admission і сумісність із реальною версією кластера. Локальний Helm не моделює reconcile.
- Single-node, local-path і MinIO на одному диску без DR. MinIO архівований. Перевірити залишок 80 GB, окремо вивантажити резервні копії, не експонувати S3. Щоденний дамп dev і Velero FSB потребують перевірки свіжості. Винесення на незалежний шифрований носій ручне. Цілі RPO 24 год і RTO 60 хв поки не доведені.
- Bootstrap, infrastructure і security залишаються довіреними. Обмежити зміни main через rulesets і CODEOWNERS. Підтвердити права й доступність review для приватного GitHub. Обліковий запис release має тільки sync двох prod Application понад read-only. Локальний admin може обійти ці обмеження. Перевірити перехід з default AppProject до зміни прав існуючого кластера. Перевірити обмежений RBAC Velero і доступ node-agent до hostPath.
- Redis захищений паролем і NetworkPolicy. Між pod-ами залишаються відкриті протоколи Redis та OTLP. Для MinIO TLS через lab-ca. Платформа лише для ізольованої мережі. Гілка не захищена, доки власник не застосує зовнішні налаштування.
- Відновлення Vault після reboot потребує unseal. Перенесення SCRAM/CA до Vault ручне. Перезапуск shop і Redis через Kyverno потребує перевірки. Час синхронізації CNPG та ESO може різнитись. При зміні адреси WSL перевірити правила UFW з консолі VM. Контролювати TTL сертифікатів і розмір індексу shop-logs. Вимкнені профілі дають OutOfSync та очікувані помилки експорту.
- ADR [02](adr/02.md), [03](adr/03.md), [04](adr/04.md), [05](adr/05.md), [06](adr/06.md), [07](adr/07.md), [08](adr/08.md) пояснюють вибір і обмеження компонентів.
