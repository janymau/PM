# Деплой MedServicePrice.kz в продакшен

Инструкция для команды: как поднять проект на сервере, включить HTTPS, проверить,
что всё работает, и где смотреть количество пользователей.

## Что получится

```
Интернет ──► Caddy (80/443, HTTPS) ──► Nginx (SPA + /api) ──► FastAPI
                                                        ├─► PostgreSQL
                                                        └─► Redis ◄── Celery worker + beat
```

Наружу открыт только Caddy. API, база и Redis доступны только внутри Docker-сети.

## 1. Сервер

- VPS с Ubuntu 22.04/24.04, **2 vCPU и 4 ГБ RAM** (минимум 2 ГБ — без ELK и
  семантического поиска, они и так выключены по умолчанию), 20 ГБ диска.
- Открытые порты: **22, 80, 443**.
- Docker с плагином Compose:

```bash
curl -fsSL https://get.docker.com | sh
```

## 2. Код и настройки

```bash
git clone https://github.com/Nuridin28/MedTech.git /opt/MedTech
cd /opt/MedTech/medserviceprice
cp .env.example .env
nano .env
```

Обязательно поменяйте в `.env` (иначе бэкенд в проде **не запустится** — это защита):

| Переменная | Что поставить |
|---|---|
| `ADMIN_API_KEY` | случайная строка от 16 символов: `openssl rand -hex 32` |
| `POSTGRES_PASSWORD` | случайный пароль: `openssl rand -hex 24` |
| `SITE_ADDRESS` | ваш домен (`example.kz`) или `:80`, если домена пока нет |
| `CORS_ORIGINS` | `https://example.kz` (адрес сайта) |

`ENVIRONMENT=production` и `DEBUG=false` выставляет сам `docker-compose.prod.yml`.

Необязательное: `OPENAI_API_KEY` + `ASSISTANT_ENABLED=true` (ИИ-ассистент),
`SMTP_*` (письма о снижении цены), `TWOGIS_API_KEY` (рейтинги клиник).

## 3. Домен и HTTPS

HTTPS нужен не только для безопасности: без него в браузере **не работают
геолокация** (сортировка «рядом со мной») и установка сайта как приложения (PWA).

- **Есть домен:** создайте A-запись на IP сервера и укажите `SITE_ADDRESS=example.kz`.
  Caddy сам получит и будет продлевать сертификат Let's Encrypt.
- **Домена нет:** можно попробовать бесплатный адрес вида `203-0-113-7.sslip.io`
  (ваш IP через дефисы) — он уже указывает на ваш сервер. Укажите его в
  `SITE_ADDRESS` и в `CORS_ORIGINS`. Сертификат на такие адреса обычно выдаётся,
  но у Let's Encrypt на них общий лимит — если Caddy не получит сертификат
  (видно в `logs caddy`), нужен свой домен.
- **Совсем без HTTPS:** `SITE_ADDRESS=:80` — сайт откроется по `http://IP-сервера`.

## 4. Запуск

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Что произойдёт само:

1. применятся миграции базы и заполнится справочник услуг;
2. так как база пустая, **поставится в очередь парсинг всех источников** — через
   несколько минут на сайте появятся цены (дальше парсинг идёт каждую ночь);
3. Caddy получит сертификат.

Чтобы не писать длинную команду каждый раз:

```bash
echo 'COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml' >> .env
docker compose ps        # теперь везде подхватываются оба файла
```

## 5. Проверка после запуска

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps   # backend должен быть healthy
curl -s https://example.kz/api/health    # {"status":"ok","database":true,"redis":true}
```

Затем в браузере:

- [ ] главная открывается, поиск (например «глюкоза») находит услуги;
- [ ] `/admin` — вход по `ADMIN_API_KEY`; в «Источники» парсинг завершился успешно;
- [ ] `/admin/audience` — после вашего захода с обычной страницы сайта появился 1 посетитель.

Если бэкенд не стартует: `docker compose ... logs backend`. Сообщение
`Unsafe production configuration: ...` значит, что в `.env` остались значения по умолчанию.

## 6. Сколько у нас пользователей

Админка → **Аудитория** (`/admin/audience`):

- **Всего посетителей** — уникальные браузеры реальных людей (цель проекта — 30);
- сегодня / за 7 дней / вернулись повторно (заходили в разные дни);
- график по дням, популярные страницы, что ищут, действия (поиски, записи, избранное).

Как считается: при первом заходе в браузере создаётся случайный идентификатор.
IP-адреса, имена и e-mail **не сохраняются**. Боты, превью ссылок в мессенджерах
и заходы в админку не учитываются. Один человек с телефона и с ноутбука — это
два посетителя.

## 7. Обновление версии

```bash
cd /opt/MedTech && git pull
cd medserviceprice
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Новые миграции базы применяются автоматически при старте бэкенда.

## 8. Резервные копии

```bash
./scripts/backup_db.sh          # дамп в ./backups, хранится 14 последних
```

Ежедневно в 02:00 через cron (`crontab -e`):

```
0 2 * * * /opt/MedTech/medserviceprice/scripts/backup_db.sh >> /var/log/msp-backup.log 2>&1
```

Восстановление:

```bash
gunzip -c backups/<файл>.sql.gz | docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  exec -T db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'
```

## 9. Полезное

| Задача | Команда (добавьте `-f docker-compose.yml -f docker-compose.prod.yml`) |
|---|---|
| Логи бэкенда | `docker compose logs -f backend` |
| Логи парсеров | `docker compose logs -f worker` |
| Перезапуск | `docker compose restart backend worker beat` |
| Запустить парсинг вручную | кнопка в `/admin` → «Источники» |
| Остановить всё (данные сохранятся) | `docker compose down` |

Лимит запросов: `RATE_LIMIT_PER_MINUTE` (по умолчанию 600 в минуту на один IP).
Он намеренно большой: целая аудитория за одним Wi-Fi выглядит как один IP.
