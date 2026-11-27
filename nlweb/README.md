# NLWeb-сервер

Слушает `POST /ask` и `GET /ask`. Ищет заметки и возвращает JSON со Schema.org: заметка кодируется как `Article`. Модель этот процесс не вызывает.

Чат — менеджер. В режиме `list` он печатает найденные заметки. В `summarize` и `generate` тот же JSON уходит в DeepSeek уже на стороне менеджера, и текст ответа пишет он.

Своей сессии у сервера нет. Поиск идёт по имени файла и тексту, без векторной базы: хранилище обходится целиком, наверх поднимаются заметки с лучшим score.

## Установка

```powershell
cd nlweb
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

В `.env` нужен `OBSIDIAN_VAULT`. Адрес по умолчанию — `http://127.0.0.1:8400`. Ключ DeepSeek здесь не используется.

## Запуск

```powershell
cd nlweb
.\.venv\Scripts\Activate.ps1
python nlweb_server.py
```

Остановка — Ctrl+C. Чат после этого запускается в менеджере с `NOTES_BACKEND=nlweb`.

## Файлы

| Файл | Роль |
|------|------|
| `nlweb_server.py` | `POST /ask` и `GET /ask`, порт 8400 |
| `notes.py` | Чтение `.md` и ранжирование `find_notes` |
