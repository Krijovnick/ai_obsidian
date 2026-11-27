# MCP-сервер

Отдаёт заметки Obsidian тремя инструментами: `list_notes`, `search_notes`, `read_note`. Модель этот процесс не вызывает. Чат и выбор инструмента живут в менеджере: он запускает `server.py` как дочерний процесс и говорит с ним по stdin/stdout.

Поиск идёт по имени файла и тексту, без векторной базы. Совпадения отдаются в порядке путей и обрываются на лимите.

## Установка

```powershell
cd mcp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

В `.env` нужен `OBSIDIAN_VAULT`. Когда сервер поднимает менеджер, путь можно задать в `.env` менеджера: дочерний процесс его наследует.

Другой MCP-host запускает сервер сам:

```powershell
python server.py
```

## Файлы

| Файл | Роль |
|------|------|
| `server.py` | Три tool, транспорт stdio |
| `notes.py` | Чтение `.md` |
