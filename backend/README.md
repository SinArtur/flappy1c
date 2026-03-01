# Telegram WebApp Game Backend (Docker-first)

## 1) Что реализовано
Бэкенд и интеграция вокруг игры:
1. `POST /api/score` принимает результат раунда.
2. Валидирует Telegram WebApp `initData` (подпись + `auth_date`).
3. Хранит лучший результат игрока (`best_score`) в БД.
4. Отдает лидерборд `GET /api/leaderboard`.
5. Публикует/обновляет пост с топом в Telegram.
6. Есть защита от спама и базовый anti-cheat.
7. Есть админ-эндпоинт `POST /api/admin/publish-top`.

По умолчанию БД: `SQLite`.  
Для прода можно переключить на PostgreSQL через `DATABASE_URL`.

## 2) Docker-архитектура
В проекте два контейнера:
1. `web` (Nginx): отдает фронтенд (`index.html`, `game.js`, `style.css`) и проксирует `/api/*` в backend.
2. `backend` (FastAPI + Uvicorn): API, валидация Telegram, БД, публикация топа.

Преимущество: фронт и API на одном origin, без отдельной ручной склейки URL.

## 3) Файлы Docker
В корне проекта:
1. `docker-compose.yml`
2. `Dockerfile.web`
3. `docker/nginx.conf`
4. `.dockerignore`

В `backend/`:
1. `Dockerfile`
2. `.dockerignore`

## 4) Требования
1. Docker 24+.
2. Docker Compose v2 (`docker compose`).
3. Токен Telegram-бота (можно добавить позже в `.env`).
4. `chat_id` канала/группы для публикации топа.

## 5) Быстрый старт локально (рекомендуется)

### Шаг 1. Подготовь `.env`
```powershell
Copy-Item backend/.env.example backend/.env
```
Linux/macOS:
```bash
cp backend/.env.example backend/.env
```

Минимально заполни в `backend/.env`:
```env
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHAT_ID=-1001234567890
ADMIN_SECRET=change-this-to-long-random-secret
TOP_SIZE=5
```

### Шаг 2. Запусти контейнеры
Из корня проекта:
```bash
docker compose up -d --build
```

### Шаг 3. Проверь, что сервисы живы
```bash
docker compose ps
curl http://localhost:8080/health
```
Ожидается:
```json
{"ok":true}
```

### Шаг 4. Открой игру
```text
http://localhost:8080
```

## 6) Локальный запуск в Telegram (HTTPS)
Telegram WebApp требует HTTPS URL. Для локальной разработки используй туннель.

Пример с ngrok:
```bash
ngrok http 8080
```

Дальше:
1. Получи `https://xxxx.ngrok-free.app`.
2. В BotFather укажи этот URL как WebApp URL.
3. В `backend/.env` выставь:
```env
CORS_ORIGINS=https://xxxx.ngrok-free.app
```
4. Перезапусти backend:
```bash
docker compose restart backend
```

## 7) Запуск на сервере (Docker)

### Шаг 1. Установи Docker
Ubuntu:
```bash
sudo apt update
sudo apt install -y docker.io docker-compose-plugin
sudo systemctl enable docker
sudo systemctl start docker
```

### Шаг 2. Залей проект на сервер
Пример пути:
```text
/opt/twa-game
```

### Шаг 3. Создай продовый `.env`
```bash
cp /opt/twa-game/backend/.env.example /opt/twa-game/backend/.env
```

Проверь минимум:
```env
APP_ENV=production
LOG_LEVEL=INFO
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
ADMIN_SECRET=...
TOP_SIZE=5
TOP_PUBLISH_COOLDOWN_SEC=60
CORS_ORIGINS=https://your-domain.com
```

### Шаг 4. Запусти контейнеры
```bash
cd /opt/twa-game
docker compose up -d --build
```

Проверка:
```bash
docker compose ps
curl http://127.0.0.1:8080/health
```

### Шаг 5. Дай HTTPS домену
Рекомендуемый вариант: Nginx на хосте + Certbot, прокси на `127.0.0.1:8080`.

Пример Nginx-конфига (`/etc/nginx/sites-available/twa-game`):
```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Включение:
```bash
sudo ln -s /etc/nginx/sites-available/twa-game /etc/nginx/sites-enabled/twa-game
sudo nginx -t
sudo systemctl reload nginx
```

HTTPS:
```bash
sudo certbot --nginx -d your-domain.com
```

После этого укажи в BotFather:
```text
https://your-domain.com
```

## 8) API

### POST `/api/score`
Тело:
```json
{
  "score": 42,
  "initData": "query_id=...&user=...&auth_date=...&hash=..."
}
```

### GET `/api/leaderboard?limit=5`
Сортировка:
1. `score DESC`
2. `updated_at ASC`
3. `user_id ASC`

### POST `/api/admin/publish-top`
Header:
```text
X-Admin-Secret: <ADMIN_SECRET>
```
Body:
```json
{
  "force": true
}
```

## 9) Полезные Docker-команды
Старт/обновление:
```bash
docker compose up -d --build
```

Логи:
```bash
docker compose logs -f
docker compose logs -f backend
docker compose logs -f web
```

Перезапуск:
```bash
docker compose restart
docker compose restart backend
```

Остановка:
```bash
docker compose down
```

Остановка с удалением тома SQLite:
```bash
docker compose down -v
```

## 10) Проверка через curl
Лидерборд:
```bash
curl "http://localhost:8080/api/leaderboard?limit=5"
```

Принудительная публикация топа:
```bash
curl -X POST "http://localhost:8080/api/admin/publish-top" \
  -H "Content-Type: application/json" \
  -H "X-Admin-Secret: change-this-to-long-random-secret" \
  -d '{"force": true}'
```

Отправка score (только с реальным `initData` из Telegram):
```bash
curl -X POST "http://localhost:8080/api/score" \
  -H "Content-Type: application/json" \
  -d '{"score": 10, "initData": "query_id=...&user=...&auth_date=...&hash=..."}'
```

## 11) Что важно для продакшена
1. Не храни `backend/.env` в git.
2. Сделай длинный случайный `ADMIN_SECRET`.
3. Ограничь `CORS_ORIGINS` реальным доменом.
4. Следи за правами бота в канале/группе (send/edit).
5. Для высокой нагрузки переходи с SQLite на PostgreSQL.

## 12) SQLite и данные
SQLite лежит в Docker volume `backend_data` (`/app/data/app.db` внутри контейнера).  
Чтобы не потерять данные:
1. не удаляй volume без необходимости;
2. делай бэкап SQLite файла перед крупными обновлениями.
