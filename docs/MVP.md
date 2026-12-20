# Локальна перевірка MVP

Compose вимагає непорожній POSTGRES_PASSWORD. Для нової БД скопіюйте
.env.example у .env і задайте власний пароль в одинарних лапках.
Файл .env ігнорується Git. Можна також експортувати змінну в оболонці.
Драйвер отримує пароль окремо від URL. У Helm зовнішній Secret має містити
готовий DATABASE_URL з URL-кодуванням спеціальних символів.

## Наявна база

Зміна .env не змінює пароль ролі у вже створеному томі.
Для попередньої локальної інсталяції збережіть той самий пароль або
задайте новий у .env та синхронізуйте його з роллю shop. Перед ротацією
зупиніть app і worker. Команда psql двічі запитає новий пароль.

```bash
docker compose stop app worker
docker compose up -d --wait postgres
docker compose exec postgres psql -U shop -d shop -c '\password shop'
```

## Запуск

```bash
docker compose up --build -d
docker compose ps -a
curl -i http://localhost:8000/ready
curl -i -H 'Content-Type: application/json' -d '{"name":"Tea","price":"12.50"}' http://localhost:8000/items
curl 'http://localhost:8000/items?offset=0&limit=100'
docker compose logs --tail=30 worker
```

Якщо у WSL не працює DNS під час збірки, використайте
`docker compose -f docker-compose.yml -f compose.wsl.yaml up --build -d`.
Мережу хоста отримують лише кроки збірки. Щоб зупинити сервіси зі збереженням
даних, виконайте `docker compose down`.

## Гарантії та обмеження

- 201 означає, що товар і запис outbox збережено. Фоновий потік API
  повторює доставку до підтвердження брокера. Доставка at-least-once.
  Повторний HTTP POST є незалежною операцією.
- Worker записує результат один раз на event_id у processed_events. Метрики
  та логи можуть пропустити запис при аварії після commit. Події без UUID,
  включно зі старим форматом, відхиляються з логом координат і збільшенням
  shop_events_rejected_total. Після цього worker підтверджує offset.
- GET читає версію каталогу в БД. Ключ Redis містить версію, offset і limit.
  Старі сторінки зникають через 30 с. Розмір сторінки за замовчуванням 100,
  максимум 500. Через Ingress доступний лише точний шлях /items.
- У dev maxUnavailable дорівнює 0. Для планового виселення єдиної репліки
  треба змінити бюджет переривань. У prod дозволено одну недоступну репліку.

## Автоматичні перевірки

```bash
.venv/bin/pytest -q
WSL_BUILD=1 .venv/bin/pytest -q integration
```

Другий тест створює окремий проєкт Compose з випадковим паролем і портами,
зупиняє тестові Kafka, Redis та PostgreSQL і видаляє лише власні контейнери
та томи. Для звичайної мережі збірки опустіть WSL_BUILD=1.
