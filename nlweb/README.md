# NLWeb

Чат по заметкам Obsidian через один HTTP-запрос. Клиент шлёт вопрос на `POST /ask`, сервер сам ищет заметки и в режимах `summarize` и `generate` вызывает модель. Ответ — JSON со Schema.org: заметка кодируется как `Article`.

Своей сессии у сервера нет. Прошлые вопросы клиент присылает в поле `prev`.

| mode | Что приходит |
|------|----------------|
| `list` | Топ заметок, без нового текста модели |
| `summarize` | Тот же список и короткое резюме |
| `generate` | Список и ответ по найденным заметкам |

Поиск идёт по имени файла и тексту, без векторной базы. Сервер обходит хранилище целиком и поднимает наверх заметки с лучшим score.

## Установка

```powershell
cd nlweb
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

В `.env` нужны `DEEPSEEK_API_KEY` и `OBSIDIAN_VAULT`. Адрес по умолчанию — `http://127.0.0.1:8400`, режим — `generate`.

## Запуск

Два терминала в этой папке. Сначала сервер, потом чат. Ревьюер, если нужна рецензия, — ещё один терминал на порту 10000. Без ревьюера ответ по заметкам всё равно печатается. Если не запущен `nlweb_server.py`, клиенту некуда слать `/ask`.

```powershell
# 1
cd nlweb
.\.venv\Scripts\Activate.ps1
python nlweb_server.py

# 2
cd nlweb
.\.venv\Scripts\Activate.ps1
python client.py
```

Пустая строка или `exit` закрывает чат. Окно `nlweb_server.py` само не гаснет: его останавливает Ctrl+C.

Тело запроса:

```json
{
  "query": "что у меня написано про nudge",
  "site": "obsidian",
  "mode": "generate",
  "streaming": false,
  "prev": ["Какие заметки про здоровье?"]
}
```

## Файлы

| Файл | Роль |
|------|------|
| `client.py` | Чат: `POST /ask`, печать ответа, отправка ревьюеру |
| `nlweb_server.py` | `POST /ask` и `GET /ask`, порт 8400 |
| `notes.py` | Чтение `.md` и ранжирование `find_notes` |
| `llm.py` | Вызов DeepSeek в режимах summarize и generate |
| `review_client.py` | Отправка готового ответа ревьюеру |
