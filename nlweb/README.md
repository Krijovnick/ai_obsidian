# NLWeb-сервер

Слушает `POST /ask` и `GET /ask`. Клиент — менеджер: он присылает вопрос и печатает ответ. Своего чата здесь нет.

| mode | Что делает сервер |
|------|-------------------|
| `list` | Топ заметок, без модели |
| `summarize` | Тот же список и короткое резюме. Текст пишет модель |
| `generate` | Список и ответ по найденным заметкам. Текст пишет модель |

`llm.py` лежит здесь, потому что в `summarize` и `generate` модель вызывает сам сервер, уже после поиска. Это не чат менеджера: менеджер в этих режимах инструмент не выбирает и получает готовый JSON.

Поиск идёт по имени файла и тексту, без векторной базы. Сервер обходит хранилище целиком и поднимает наверх заметки с лучшим score. Своей сессии нет: прошлые вопросы приходят в поле `prev`.

## Установка

```powershell
cd nlweb
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

В `.env` нужны `DEEPSEEK_API_KEY` и `OBSIDIAN_VAULT`. Адрес по умолчанию — `http://127.0.0.1:8400`.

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
| `llm.py` | DeepSeek для режимов summarize и generate |
