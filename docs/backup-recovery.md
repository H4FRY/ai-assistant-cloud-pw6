# Практические занятия 7–8: резервное копирование и восстановление

## Хранилище

API хранит диалоги, тестовые организации и usage-счётчики в SQLite `/data/assistant.sqlite3`, размещённой в именованном томе Compose `data`. Файлового хранилища нет. Скрипт использует SQLite Online Backup API, чтобы сделать согласованную копию в `/backups` (каталог `backups/` на хосте), отдельно от основного тома. JSON рядом с копией содержит UTC-время снимка.

## Воспроизведение

Запускайте отдельный Compose-проект, чтобы не менять данные `pw6-demo`. Для автономного теста задайте `OLLAMA_MOCK=true`.

```bash
mkdir -p backups
OLLAMA_MOCK=true docker compose -p pw78-demo --profile ui up --build -d
BASE=http://127.0.0.1:8086
TOKEN=pw6-test-alpha
curl --fail --retry 20 --retry-all-errors "$BASE/health"
```

Создайте пять разных записей через API и сохраните IDs/тело ответа:

```bash
for text in 'Backup record 1: alpha' 'Backup record 2: bravo' 'Backup record 3: charlie' 'Backup record 4: delta' 'Backup record 5: echo'; do
  curl --fail -sS "$BASE/chat" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d "$(python3 -c 'import json,sys; print(json.dumps({"message":sys.argv[1]}))' "$text")"
  echo
done | tee docs/backup-records-before.jsonl
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
docker compose -p pw78-demo exec -T api python scripts/storage.py backup "/backups/pw78-$STAMP.sqlite3"
```

Создайте ещё две записи, затем сохраните список из семи:

```bash
for text in 'Post-backup record 6: foxtrot' 'Post-backup record 7: golf'; do
  curl --fail -sS "$BASE/chat" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d "$(python3 -c 'import json,sys; print(json.dumps({"message":sys.argv[1]}))' "$text")"
  echo
done
curl --fail -sS "$BASE/conversations" -H "Authorization: Bearer $TOKEN" | tee docs/backup-records-seven.json
```

Смоделируйте потерю изолированного тома. Сохраните UTC-время сбоя; чистое приложение должно вернуть пустую историю:

```bash
FAILURE_START=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo "$FAILURE_START" | tee docs/failure-start.txt
docker compose -p pw78-demo --profile ui down -v
OLLAMA_MOCK=true docker compose -p pw78-demo --profile ui up --build -d
curl --fail --retry 20 --retry-all-errors "$BASE/health"
curl --fail -sS "$BASE/conversations" -H "Authorization: Bearer $TOKEN" | tee docs/after-failure-empty.json
```

Восстановите при остановленном API, затем проверьте историю и возможность записи:

```bash
docker compose -p pw78-demo stop api
docker compose -p pw78-demo run --rm --no-deps api python scripts/storage.py restore "/backups/pw78-$STAMP.sqlite3"
OLLAMA_MOCK=true docker compose -p pw78-demo --profile ui up -d api
curl --fail --retry 20 --retry-all-errors "$BASE/health"
curl --fail -sS "$BASE/conversations" -H "Authorization: Bearer $TOKEN" | tee docs/after-restore-five.json
curl --fail -sS "$BASE/chat" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"message":"Recovery write check"}' | tee docs/recovery-write.json
curl --fail -sS "$BASE/conversations" -H "Authorization: Bearer $TOKEN" | tee docs/after-recovery-write.json
```

Сверьте IDs, сообщения и ответы первых пяти объектов с `backup-records-before.jsonl`; объектов 6–7 в восстановленном снимке нет. Новая запись должна вернуть HTTP 201 и появиться в GET. После демонстрации: `docker compose -p pw78-demo --profile ui down -v`.

## Результаты и анализ

Заполните реальными значениями из evidence-файлов:

| Показатель | Результат |
| --- | --- |
| Пять исходных записей | `c9c84a3f`, `d1168b2b`, `6be2654e`, `d05bff89`, `b5324a24` (полные UUID и содержимое — в API evidence) |
| Время снимка UTC | 2026-12-07 11:48:12.830753 UTC (`backups/pw78-20261207T114812Z.sqlite3.json`) |
| Семь записей перед сбоем | `backup-records-seven.json` |
| Время сбоя / пустая история | 2026-12-07 11:48:41.775106 UTC; `after-failure-empty.json` содержит `[]` |
| После восстановления | пять исходных записей с прежним содержимым |
| Фактически потеряно | две записи: `8cc3027a-35e4-4541-b1f1-ba855609cd1e`, `557a40d2-9fb9-486c-9829-a8268fdad137` |
| Новая запись | HTTP 201; `69050c77-b9db-4d14-ab8e-bc4432d18d18` успешно считана через GET |
| Время восстановления (RTO измеренное) | 45,956 с: от 11:48:41.775106 до успешной проверки в 11:49:27.731094 UTC |
| Потенциальный период потери (RPO измеренное) | 28,944 с: от снимка до сбоя |

Предлагаемые цели для демонстрационного SaaS: RTO 15 минут, RPO 24 часа при ежедневном резервировании. Измеренный RTO 45,956 с меньше 15 минут; измеренный RPO-интервал 28,944 с меньше 24 часов — обе цели достигнуты в этом опыте. Фактически потеряны две записи, сделанные после снимка. Восстановлено ровно пять записей, так как снимок сделан после первых пяти и до записей 6–7. Более частые снимки уменьшают максимальный интервал потенциальной потери примерно до интервала между копиями; количество потерянных записей определяется интенсивностью записи.

## Скрипты

- `python scripts/storage.py backup /backups/name.sqlite3` создаёт согласованную копию и метаданные времени.
- `python scripts/storage.py restore /backups/name.sqlite3` проверяет `PRAGMA integrity_check` и атомарно устанавливает файл. API должен быть остановлен.
