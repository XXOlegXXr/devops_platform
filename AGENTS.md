# Правила для агента (проєкт devops_platform)

## Контекст
Навчальна production-style GitOps-платформа в локальній лабораторії: WSL2 (пульт керування) + VM "k8s" (k3s у VMware).
Повні вимоги: docs/REQUIREMENTS.md. Виконуй лише той етап, який я назву.

## Правила
- Працюй тільки з файлами цього репозиторію.
- Не підключайся до VM по SSH. Не виконуй kubectl, helm install/upgrade, ansible-playbook, terraform apply, docker push.
- Дозволені локальні перевірки: pytest, helm lint, helm template, ansible-lint, ansible-playbook --syntax-check, terraform fmt/validate, yamllint, docker build, docker compose.
- Замість команд проти VM пиши мені точні команди й пояснення, що вони роблять.
- Ніяких реальних секретів у файлах. Тільки .env.example, Sealed Secrets/Vault, змінні CI.
- Docker: multi-stage, непривілейований користувач, без тега latest.
- Helm: probes, resources requests/limits, values для dev і prod.
- Малі зміни, окремі коміти зі зрозумілими повідомленнями, робота в гілці етапу.
- Після етапу: запусти перевірки, покажи результат, перелічи файли, дай чек-лист ручної перевірки і зупинись.
