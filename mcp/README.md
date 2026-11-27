# MCP

Чат по заметкам Obsidian. Модель сама вызывает инструменты `list_notes`, `search_notes` и `read_note`. `client.py` поднимает `server.py` как дочерний процесс и говорит с ним по stdin/stdout, отдельное окно сервера не нужно.

Поиск идёт по имени файла и тексту, без векторной базы. Совпадения отдаются в порядке путей и обрываются на лимите.

## Установка

```powershell
cd mcp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

В `.env` нужны `DEEPSEEK_API_KEY` и `OBSIDIAN_VAULT`.

## Запуск

Ревьюер, если нужна рецензия, — отдельный терминал на порту 10000. Без него ответ по заметкам всё равно печатается.

```powershell
cd mcp
.\.venv\Scripts\Activate.ps1
python client.py
```

Пустая строка или `exit` закрывает чат.

Другой MCP-host может запустить сервер сам:

```powershell
python server.py
```

## Файлы

| Файл | Роль |
|------|------|
| `client.py` | Чат: вопрос, вызовы tools, отправка ревьюеру |
| `server.py` | MCP: три tool, транспорт stdio |
| `notes.py` | Чтение `.md` |
| `llm.py` | Вызов DeepSeek |
| `review_client.py` | Отправка готового ответа ревьюеру |
