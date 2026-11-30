# AI Assistant Cloud · Practical Work 6

Учебный SaaS-сервис с AI-чатом и двумя тестовыми организациями. React показывает чат, историю и тариф. FastAPI проверяет токен, ограничивает число запросов и сохраняет историю в SQLite. Ответы генерирует локальная модель Ollama `llama3.2`.

## Быстрый запуск

Понадобятся запущенные Docker с командой `docker compose` и Ollama. На macOS и Windows можно использовать Docker Desktop. [Установка Docker Compose](https://docs.docker.com/compose/install/) · [Установка Ollama](https://ollama.com/download)

1. Запустите Ollama на компьютере. Откройте приложение Ollama или выполните `ollama serve` в отдельном терминале, если сервер ещё не запущен.
2. Выполните команды из корня проекта, где лежит `compose.yaml`.

   ```sh
   ollama pull llama3.2
   docker compose -p pw6-demo --profile ui up --build -d
   docker compose -p pw6-demo --profile ui ps
   ```

3. Откройте [React-интерфейс на порту 8085](http://127.0.0.1:8085/) или [Swagger UI на порту 8086](http://127.0.0.1:8086/docs). [Проверка доступности API](http://127.0.0.1:8086/health)

Compose собирает из исходников API и React, запускает их в контейнерах и проксирует запросы из браузера к API через Nginx. Для этого запуска достаточно Docker и Ollama. При первом запросе в чат дождитесь загрузки модели.

### Подключение Ollama на Linux

API в контейнере обращается к Ollama по адресу `http://host.docker.internal:11434`. При использовании Docker Engine на Linux настройте `OLLAMA_HOST` так, чтобы Ollama слушала на интерфейсе, доступном контейнерам. Для Ollama, запущенной как служба, задайте переменную в настройках systemd и перезапустите службу. Если Ollama работает по другому адресу, задайте `OLLAMA_URL` для Compose. [Настройка адреса Ollama](https://docs.ollama.com/faq#how-can-i-expose-ollama-on-my-network)

### Настройки и остановка

При необходимости создайте `.env` рядом с `compose.yaml` и переопределите нужные параметры.

| Переменная | Значение по умолчанию |
| --- | --- |
| `FRONTEND_PORT` | `8085` |
| `API_PORT` | `8086` |
| `OLLAMA_URL` | `http://host.docker.internal:11434` |
| `OLLAMA_MODEL` | `llama3.2` |

Если порт занят, задайте свободный порт в `.env` и используйте его при открытии сервиса. Для диагностики используйте `docker compose -p pw6-demo --profile ui logs -f api web`. Если чат возвращает `502`, проверьте, что Ollama запущена, нужная модель есть в выводе `ollama list` и контейнеру доступен адрес `OLLAMA_URL`.

```sh
docker compose -p pw6-demo --profile ui down
```

Команда останавливает контейнеры. Именованный том SQLite сохраняет историю и учёт запросов для следующего запуска.

## Тестовые аккаунты

При первом запуске API создаёт базу и инициализирует оба аккаунта с пустой историей и полным лимитом. Тестовые токены предназначены для локального демо.

| Аккаунт | Организация | Тариф | Запросов в сутки | Bearer-токен |
| --- | --- | --- | ---: | --- |
| A | Company Alpha | Free | 10 | `pw6-test-alpha` |
| B | Company Beta | Pro | 100 | `pw6-test-beta` |

В React выберите **Alpha** или **Beta** в боковом меню и отправьте запрос. В Swagger нажмите **Authorize** и вставьте только токен. Лимит обновляется в **00:00 UTC**. Удаление записи из истории не возвращает использованный запрос.

## Запросы к API

Примеры написаны для Bash или Zsh. При изменении `API_PORT` укажите фактический порт в `BASE`.

```sh
BASE=http://127.0.0.1:8086
TOKEN_A=pw6-test-alpha
TOKEN_B=pw6-test-beta

curl -i "$BASE/chat" \
  -H "Authorization: Bearer $TOKEN_A" -H "Content-Type: application/json" \
  -d '{"message":"Give one tip for writing readable Python code."}'

curl -i "$BASE/chat" \
  -H "Authorization: Bearer $TOKEN_B" -H "Content-Type: application/json" \
  -d '{"message":"Write a short slogan for a city bicycle shop."}'

curl -i "$BASE/conversations" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/conversations" -H "Authorization: Bearer $TOKEN_B"
curl -i "$BASE/subscription" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/subscription" -H "Authorization: Bearer $TOKEN_B"
```

Скопируйте поле `id` из ответа на запрос B и подставьте его в `B_ID`. Первые три вызова покажут, что B видит свою запись, A получает `404` и B по-прежнему получает ту же запись.

```sh
B_ID='paste-B-record-id-here'
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_B"
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_B"
```

Ту же проверку можно показать в React. Откройте запись под **Beta**, нажмите **Копировать ID** и вставьте ID в панель **Проверка доступа**. Переключитесь на **Alpha** и проверьте тот же ID.

| Маршрут | Результат |
| --- | --- |
| `POST /chat` | `201` с сохранённой записью и ответом модели. `429` при исчерпании лимита. `502` при ошибке Ollama. |
| `GET /conversations` | История текущей организации. |
| `GET /conversations/{id}` | Своя запись или `404`, если запись недоступна. |
| `DELETE /conversations/{id}` | `204` для своей записи или `404`, если запись недоступна. |
| `GET /subscription` | Тариф, использованные и оставшиеся запросы, время сброса. |

Для этих маршрутов отсутствующий или неверный токен даёт `401`. Сервер определяет организацию по хешу токена и применяет её ID ко всем операциям с историей.

## Проверки для ПР № 6

Скрипт проверяет работу обоих аккаунтов, изоляцию записей и дневной лимит. Запускайте его на пустой базе. Команды ниже создают отдельный Compose-проект с уникальным именем и API на порту `8087`, чтобы не расходовать лимит в основном демо. Для скрипта нужны Bash, Python 3.11+ и системная база часовых поясов. На Windows можно запустить этот блок в WSL с доступом к Docker.

```bash
CHECK_PROJECT="pw6-check-$(date +%s)"
API_PORT=8087 docker compose -p "$CHECK_PROJECT" up --build -d api

curl --fail --retry 10 --retry-all-errors http://127.0.0.1:8087/health
python3 scripts/verify.py --url http://127.0.0.1:8087 --output "/tmp/$CHECK_PROJECT"

API_PORT=8087 docker compose -p "$CHECK_PROJECT" down
```

Скрипт сохраняет таблицу ожидаемых и фактических результатов в `test-results.md`, а запросы и ответы — в `http-evidence.jsonl`. В репозитории уже есть [результаты проверки в Docker](docs/test-results.md) и [запись 55 HTTP-обменов](docs/http-evidence.jsonl).

## Проектирование и изменения

Исходное описание приложено в [отчёте ПР № 5](docs/practical-work-5.docx). В реализации использованы имена Company Alpha и Company Beta из сценариев проверки отчёта. Для демонстрации добавлен React-интерфейс с переключателем тестовых аккаунтов, отображением тарифа и проверкой доступа к записи по ID.

FastAPI и SQLite работают в контейнере, Ollama — на компьютере. Сервер резервирует запрос перед генерацией. При успешной генерации он сохраняет запись и учитывает расход в одной транзакции. При ошибке генерации резерв освобождается.

Для разработки React отдельно от Docker см. [инструкции по запуску Vite](frontend/README.md).
