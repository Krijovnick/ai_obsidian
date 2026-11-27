# MCP-сервер

Отдаёт заметки Obsidian тремя инструментами: `list_notes`, `search_notes`, `read_note`. Модель этот процесс не вызывает. Слушает HTTP, по умолчанию `http://127.0.0.1:8100/mcp`. Менеджер к нему подключается по адресу `MCP_URL` и может работать на другой машине.

Поиск идёт по имени файла и тексту, без векторной базы. Совпадения отдаются в порядке путей и обрываются на лимите.

## Установка

```powershell
cd mcp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

В `.env` нужен `OBSIDIAN_VAULT` — путь к хранилищу на этой машине.

## Запуск

```powershell
python server.py
```

Чтобы сервер был доступен не только с этого компьютера, в `.env` поставь `MCP_HOST=0.0.0.0`. В менеджере тогда `MCP_URL=http://адрес-этой-машины:8100/mcp`.

## Файлы

| Файл | Роль |
|------|------|
| `server.py` | Три tool, HTTP `/mcp` |
| `notes.py` | Чтение `.md` |
