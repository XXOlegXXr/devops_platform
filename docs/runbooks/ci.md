# Доставка і захист prod

## До першого merge

1. У Settings → Rules → Rulesets захистити main. Увімкнути Require a pull request, Require review from Code Owners, Dismiss stale approvals, Require approval of most recent push, Require branches to be up to date. Заборонити force push, видалення й bypass для людей та ботів. Потрібні два незалежні погодження. У .github/CODEOWNERS вказаний власник репозиторію. Призначити іншого наявного reviewer з write для PR самого власника або команду в організації. Не відкривати prod без незалежного reviewer.
2. Після першого безпечного запуску PR позначити application, iac, gitops і security обов’язковими перевірками. Відсутність runner чи недоступність бази Trivy має зупиняти merge. У приватному репозиторії перевірити підтримку правил тарифом GitHub.
3. Створити Environments dev і prod з deployment branches main only. У prod увімкнути Required reviewers, Prevent self-review та вимкнути admin bypass. Додати окремому bot-акаунту мінімальний доступ до цього репозиторію. Задати PROMOTION_BOT як repository variable з login цього бота. В обидва environments через UI додати PROMOTION_TOKEN як короткоживучий fine-grained PAT бота з Contents і Pull requests write лише для цього репозиторію. Не давати bypass чи доступ до workflows. PR бота запускає перевірки. Видача токена prod відбувається після review.
4. У Settings → Actions обмежити GITHUB_TOKEN за замовчуванням до read. Дозволити workflow publish запис у власний GHCR. Package shop-app повинен бути **Private**. Перевірити успадкування прав репозиторію і grant Actions access. Якщо пакет вже був публічним, зміна видимості не відкликає наявні копії.
5. Для читання GHCR створити окремий обліковий запис із доступом лише до пакета і classic PAT зі scope read:packages. Це інший токен, ніж PROMOTION_TOKEN. Завантажити до Vault за PROGRESS. У Sigstore Rekor може бути публічно видно назву workflow й digest.
6. Для першого злиття зберегти історію platform-build через merge commit. Початкові Application посилаються на c0e171a і рендерять порожній чарт до першого promotion. При squash без збереження гілки цей SHA може стати недоступним.

## Шлях релізу

Після push коду в main CI перевіряє образ, публікує, підписує digest і засвідчує SPDX. Для dev створює PR лише з gitops/core/shop-dev.yaml. Після review та merge профіль core і dev відстежать новий SHA. Через paths-ignore зміна лише Application не запускає повторну збірку. Немає запису безпосередньо в main. Перед dev merge перевірити готовність БД, ESO, Kafka й signed-shop. Не зливати застарілі promotion PR.

```bash
git switch main
git pull --ff-only
gh pr list --state open --search 'Promote dev'
python3 scripts/release.py check
```

Після merge dev, перевірки API й підпису з PROGRESS запустити promotion на main. Reviewer має перевірити SHA і digest з run, потім незалежний code owner переглядає PR. Guard перевіряє репозиторій, автора, гілку promote/prod-*, рівно один файл і збіг із dev. При зміні dev створити новий PR. Бот і люди з правами administration залишаються довіреною межею. Локально перевірити саме злитий стан.

```bash
gh workflow run delivery.yaml --ref main
gh run list --workflow delivery.yaml --limit 5
gh pr list --state open --search 'Promote prod'
# після погодження і merge
git pull --ff-only
python3 scripts/release.py check-prod
argocd app get shop-prod --hard-refresh
```

Для Argo створити пароль локального акаунта release через інтерактивний запит адміністратора. Передати через менеджер секретів. Далі входити цим акаунтом лише для повного sync db-prod і shop-prod. Не передавати --revision, не виконувати selective sync ресурсів застосунку, бо PreSync при selective sync не запускається. Власник admin і Kubernetes cluster-admin залишаються привілейованими, використовувати їх тільки для bootstrap та обслуговування.

```bash
argocd account update-password --account release
argocd login localhost:8443 --username release --insecure
argocd account can-i sync applications prod/shop-prod
argocd account can-i update applications prod/shop-prod
argocd account can-i override applications prod/shop-prod
```

Очікування — yes, no, no. Лише localhost port-forward. Відкат через revert релізу dev, перевірку старої підписаної пари та нове погодження prod. Якщо dev уже просунувся далі, вибрати конкретний попередній PR, не змішувати ревізії чарту й образу.

```bash
git switch -c revert-dev
git revert "$(git log -1 --format=%H -- gitops/core/shop-dev.yaml)"
git push -u origin revert-dev
gh pr create --base main --fill
# після merge, перевірки dev і сумісності схеми БД
gh workflow run delivery.yaml --ref main
```

Git revert не відкочує PostgreSQL. Для несумісних міграцій потрібен окремий план відновлення.

## Негативна перевірка підпису

Після успішної перевірки підписаного $ref з PROGRESS використати наявний у приватному GHCR OCI-маніфест attestation як ресурс без власного підпису. Цей тест використовує тільки server-side dry run. Він не запускає вміст. Потрібен Cosign 2.5.3 з типовим legacy storage для attestation. Якщо немає такого маніфесту, взяти наявний непідписаний тестовий digest того самого пакета. Не зараховувати помилки DNS, авторизації, відсутність маніфесту або timeout як відмову перевірки підпису.

```bash
set -euo pipefail
artifact=$(cosign triangulate --type attestation "$ref")
digest=$(docker buildx imagetools inspect "$artifact" | awk '/^Digest:/ {print $2; exit}')
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]
unsigned="ghcr.io/xxolegxxr/shop-app@$digest"
docker buildx imagetools inspect "$unsigned" >/dev/null
if kubectl -n dev run unsigned-test --image="$unsigned" --dry-run=server >.tools/admission.log 2>&1; then
  echo 'FAIL unsigned image accepted'
  exit 1
fi
grep -Ei 'signed-shop|verify-shop' .tools/admission.log
grep -Ei 'no signatures|signature.*(missing|not found)|no matching signatures' .tools/admission.log
```

Окремо переконатися, що справжній shop-dev працює. Тест з фіктивним неіснуючим digest не підтверджує перевірку підпису.
