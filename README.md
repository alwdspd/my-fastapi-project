# ToDo и Short URL на FastAPI

Два независимых сервиса на FastAPI. Каждый при старте создаёт свою таблицу SQLite и предоставляет Swagger UI по адресу `/docs`.

| Сервис | Директория | Swagger UI | База SQLite |
| --- | --- | --- | --- |
| ToDo | `todo_app/` | http://localhost:8000/docs | `todo.sqlite3` |
| Short URL | `shorturl_app/` | http://localhost:8001/docs | `shorturl.sqlite3` |

## Запуск без Docker

Нужны Python 3.10+ и SQLite 3.35+ в составе Python. Команды приведены для Bash. На Windows для активации окружения в Git Bash используйте `source .venv/Scripts/activate`.

В первом терминале из корня проекта:

```bash
cd todo_app
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

Во втором терминале из корня проекта:

```bash
cd shorturl_app
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --port 8001
```

При локальном запуске базы создаются в поддиректориях `data/` каждого сервиса. Переменная окружения `DATA_DIR` задаёт другую директорию.

## Запуск через Docker

Из корня проекта:

```bash
docker build -t todo-service:latest todo_app/
docker build -t shorturl-service:latest shorturl_app/

docker volume create todo_data
docker volume create shorturl_data

docker run -d --name todo-service -p 8000:80 -v todo_data:/app/data todo-service:latest
docker run -d --name shorturl-service -p 8001:80 -v shorturl_data:/app/data shorturl-service:latest
```

Если хостовый порт занят, замените число слева от двоеточия и открывайте Swagger UI на выбранном порту. В контейнерах Uvicorn слушает порт `80`. Оба сервиса записывают SQLite в `/app/data`, а Docker хранит этот каталог в соответствующем именованном томе.

## API

| Метод и путь | Действие | Код успеха |
| --- | --- | --- |
| `POST /items` | Создать задачу. Поля `title`, `description` (необязательное), `completed` (по умолчанию `false`) | 201 |
| `GET /items` | Получить все задачи по возрастанию ID | 200 |
| `GET /items/{item_id}` | Получить задачу по ID | 200 |
| `PUT /items/{item_id}` | Заменить задачу. Тело запроса такое же, как при создании | 200 |
| `DELETE /items/{item_id}` | Удалить задачу | 204 |
| `POST /shorten` | Сократить HTTP- или HTTPS-адрес. В ответе `short_id`, `full_url` и `short_url` | 201 |
| `GET /{short_id}` | Перенаправить на исходный адрес | 307 |
| `GET /stats/{short_id}` | Получить JSON с полями `short_id` и `full_url` | 200 |

Запрос неизвестной задачи или короткой ссылки возвращает `404`. Ошибки валидации запроса возвращают `422`.

## Проверка с curl

Создайте задачу и получите список:

```bash
curl -i -X POST http://localhost:8000/items \
  -H 'Content-Type: application/json' \
  -d '{"title":"Проверить FastAPI","description":"Данные в SQLite"}'
curl -i http://localhost:8000/items
```

В следующих командах замените `1` на ID из ответа:

```bash
curl -i http://localhost:8000/items/1
curl -i -X PUT http://localhost:8000/items/1 \
  -H 'Content-Type: application/json' \
  -d '{"title":"Проверить FastAPI","completed":true}'
```

Создайте короткую ссылку, подставьте возвращённый `short_id` и проверьте редирект и JSON:

```bash
curl -i -X POST http://localhost:8001/shorten \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com/articles?category=python"}'

short_id='ПОДСТАВЬТЕ_ID'
curl -i "http://localhost:8001/${short_id}"
curl -i "http://localhost:8001/stats/${short_id}"
```

Первый GET возвращает `307` и заголовок `Location` с исходным URL. Второй возвращает JSON.

Проверьте сохранение данных и удаление задачи:

```bash
docker restart todo-service shorturl-service
curl -i http://localhost:8000/items
curl -i "http://localhost:8001/stats/${short_id}"
curl -i -X DELETE http://localhost:8000/items/1
curl -i http://localhost:8000/items/1
```

После перезапуска список содержит созданную задачу, а статистика содержит исходный URL. После удаления задачи последний GET возвращает `404`.
