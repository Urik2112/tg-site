БЕСПЛАТНЫЙ ДЕПЛОЙ (Render Web Service + Neon Postgres + UptimeRobot)

1. neon.com -> создать проект -> Connection string (postgresql://...) = DATABASE_URL.
2. GitHub: заменить bot.py, requirements.txt, render.yaml и добавить fun.py в репозитории (Add file -> Upload files).
   Папку assets (внутри assets/onboarding 12 файлов .mp4 с анимациями инструкции) загрузить туда же
   (Add file -> Upload files, перетащить папку assets целиком; внутри также assets/fonts для картинок).
3. Render: New -> Blueprint -> репозиторий. Ввести BOT_TOKEN и DATABASE_URL.
4. Скопировать адрес сервиса (https://clerkdesk-bot-xxxx.onrender.com).
5. uptimerobot.com -> New monitor -> HTTP(s) -> этот адрес -> интервал 5 минут.
6. Остановить локального бота.

ЛОКАЛЬНО: .env с BOT_TOKEN и DATABASE_URL, затем python3 bot.py


РЕЗЕРВНЫЙ ИИ GROQ (необязательно)
В Render → Environment добавьте GROQ_API_KEY (секретный ключ из GroqCloud).
Дополнительные переменные имеют значения по умолчанию:
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL=openai/gpt-oss-120b
GROQ_REASONING=low
Не публикуйте API-ключи в чатах и репозитории.


ЦЕПОЧКА ИИ: Gemini -> Groq -> SambaNova Cloud
Порядок фиксированный. Следующий провайдер пробуется при 408/429/5xx, 401/403/404, тайм-ауте,
сетевой ошибке или пустом ответе. Ошибка запроса (400/422) тоже переносится на следующего провайдера, но в паузу провайдер из-за неё не уходит.
Не настроенный провайдер (нет ключа или модели) пропускается. LLM_FALLBACK_MODEL, если задана,
пробуется последней. После 2 ошибок подряд провайдер пропускается на 60 с (LLM_COOLDOWN).

SAMBANOVA (второй резерв, бесплатно)
1. cloud.sambanova.ai -> регистрация -> API Keys -> создать ключ.
2. НЕ привязывать карту/платёжный метод: с картой аккаунт переходит с Free на Developer tier.
3. Render -> Environment: SAMBANOVA_API_KEY=<ключ>, SAMBANOVA_MODEL=gpt-oss-120b
   (SAMBANOVA_BASE_URL=https://api.sambanova.ai/v1 уже по умолчанию).
Лимиты Free tier по документации SambaNova: 20 запросов/мин, 20 запросов/сутки, 200 000 токенов/сутки.

В логах Render ищите строки [AI]: какой провайдер и модель вызваны, время, причина переключения.


РАСПОЗНАВАНИЕ ГОЛОСА (.stt, .autostt)
Используется Groq Whisper: достаточно GROQ_API_KEY. Модель по умолчанию whisper-large-v3-turbo
(меняется переменной GROQ_STT_MODEL). Без ключа Groq берутся LLM_API_KEY и STT_MODEL.

БАЗА И ПЛАНИРОВЩИК
Рассылки по расписанию (.later) хранятся в таблице later.
Напоминания (.remind), таймеры (.timer) и отложенные посты (/post) хранятся в БД (таблицы jobs, posts) и
планируются в памяти, поэтому переживают перезапуск. Раз в 15 минут воркер подхватывает отложенное из БД.
Алиасы команд (.alias) лежат в таблице aliases. Все таблицы создаются автоматически при старте.

ПРОВЕРКА ПОСЛЕ ДЕПЛОЯ
В чате: .status (аптайм, БД, задержка, ИИ-провайдеры, очередь).
