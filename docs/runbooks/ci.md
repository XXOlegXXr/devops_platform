# Доступ і випуск

У Settings → Environments → prod заздалегідь створити Required reviewers, заборонити self-review і дозволити тільки main. Якщо тариф приватного репозиторію цього не підтримує, не запускати promotion. Дозволити GitHub Actions запис тегів у main згідно з правилами гілки. Захистити GitOps і workflow через review. CI не отримує kubeconfig.

Після першої збірки відкрити профіль GitHub → Packages → shop-app → Package settings → Danger Zone → Change visibility → Public. Перевірити анонімне завантаження у свіжому Docker config. Код застосунку всередині образу стане публічним.

```bash
tag=$(awk '/tag:/ {gsub(/"/,"",$2);print $2}' gitops/images/dev.yaml)
docker --config "$(mktemp -d)" pull "ghcr.io/xxolegxxr/shop-app:$tag"
gh workflow run delivery.yaml --ref main
```

Після review перевірити diff prod та виконати ручний sync з PROGRESS. Відкат через PR з git revert коміту promotion, потім повторний sync. При конфлікті push перевірити новий main перед повтором. Міграції БД відкат Git не скасовує.
