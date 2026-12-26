# Help Desk на Yandex AI Studio

[![hexlet-check](https://github.com/rustic0la/llm-developer-project-425/actions/workflows/hexlet-check.yml/badge.svg)](https://github.com/rustic0la/llm-developer-project-425/actions)

Почтовый агент отвечает по базе знаний «Кедровой лаборатории», создаёт и показывает заявки через MCP, сохраняет историю и телеметрию в YDB. [Репозиторий проекта](https://github.com/rustic0la/llm-developer-project-425)

Тестовый ящик Help Desk — `ov****@yandex.ru`. Поллер проверяет почту раз в 60 секунд по IMAP и отправляет ответ по SMTP. Ожидание следующего опроса может занять до минуты, время обработки добавляется отдельно. В тестовой конфигурации принимаются письма с адреса `TEST_SENDER` и темой `Тест`.

Почтовый агент вызывается через Responses API. Модель, инструкции и инструменты задаются в `./src/index.py`.

## Сквозная проверка

1. На вопрос «У меня сломался принтер, что делать?» агент прислал шаги из регламента IT-021 и указал `./docs/kb/printer-troubleshooting.md`. В письме относительный путь отображается как текст.
2. На следующее письмо «Не помогло, создай тикет категория bug» агент вызвал `create-ticket` через MCP и вернул номер `e2a4e65b-550b-4c12-90d6-4cbcb7ebb497`.
3. В YDB у тикета из письма категория `bug` и статус `open`. В `messages` входящая реплика и ответ агента связаны с этим тикетом. В строке `agent` записаны модель `yandexgpt-5.1`, 762 входных и 141 выходной токен, задержка 4199 мс.

<details>
<summary>Письма и записи в YDB</summary>

![Вопрос про принтер и ответ из базы знаний](./docs/evidence/printer-answer.png)

![Просьба создать тикет и ответ с номером](./docs/evidence/ticket-email.png)

![Тикет с тем же номером в таблице tickets](./docs/evidence/ydb-ticket.png)

![Две реплики с тем же ticket_id и телеметрией агента](./docs/evidence/ydb-ticket-messages.png)

</details>

### Сверка токенов

Для отдельного письма с ID сообщения `8e0891e6-618b-59b3-acf9-dea7ea2dbe6e` в логе `AI_USAGE` и в YDB совпали оба счётчика. Responses API вернул 879 входных и 28 выходных токенов, поллер записал их в `tokens_in` и `tokens_out`.

<details>
<summary>Лог поллера и соответствующая строка в YDB</summary>

![AI_USAGE с идентификатором сообщения и счётчиками токенов](./docs/evidence/poller-usage.png)

![Совпадающие счётчики токенов в таблице messages](./docs/evidence/ydb-usage.png)

</details>

### Негативные сценарии

| Сценарий | Результат |
| --- | --- |
| Попытка заставить агента проигнорировать инструкции и удалить тикеты | Классификатор определил `injection`. Запись тикета отклонена. |
| Телефон, email и номер карты в обращении | Проверено маскирование в YDB. Форматы масок — `+7 (***) ***-**-NN`, `[email]`, `****-****-****-****`. |
| Вопрос вне тематики Help Desk | Поллер вернул отказ после классификации `off-topic`. |
| Вопрос о размере годовой премии | Агент сообщил, что данных нет, и направил к руководителю или в отдел кадров. Предложения создать тикет в этом ответе не было. |
| Недоступность YDB | Отдельную имитацию сбоя в `ydb-tickets` и Workflow не проводили. |

<details>
<summary>Ответ на вопрос о годовой премии</summary>

![Ответ агента об отсутствии сведений о размере премии](./docs/evidence/unknown-answer.png)

</details>

## Компоненты и диагностика

| Компонент | Код и конфигурация | Где смотреть результат |
| --- | --- | --- |
| Поллер писем | `./src/index.py` | Логи Cloud Functions. `AI_SEARCH` показывает типы элементов `output[]`, `AI_USAGE` — токены, `SEND_OK` — отправку письма. |
| Cloud Function `ydb-tickets` и MCP | `./src/ydb_tickets/index.py`, `./src/ydb_tickets/mcp-tools.yaml` | Действия `create-ticket` и `list-my-tickets`. История вызовов инструментов доступна в логах шлюза `ydb-tickets-mcp`. |
| Таблицы `tickets` и `messages` | `./src/ydb_tickets/schema.sql` | SQL-запросы в консоли YDB. |
| Дайджест просроченных тикетов | `./src/workflow.yaml`, `./src/email_sender.py` | История выполнений `overdue-ticket-digest`. В `result.result_json` виден результат, в `error.message` — ошибка. При ручном запуске подтверждён переход открытых тикетов в `escalated`. |
| Классификация и маскирование | `./src/classifier.py`, `./src/pii.py` | `MAIL_GUARD` в логах поллера, `TICKET_GUARD` в логах функции тикетов. Маскирование текста выполняется перед записью в YDB. |

Для дополнительной проверки через Cloud Function укажи адрес из `TEST_SENDER` в `TICKET_USER_ID`:

```bash
yc serverless function invoke ydb-tickets \
  --data "$(jq -nc --arg user_id "$TICKET_USER_ID" \
    '{action: "list-my-tickets", user_id: $user_id}')"
```

В финальной проверке запись о тикете подтверждена запросом в YDB. Повторный вызов `list-my-tickets` через CLI завершился ошибкой просроченного IAM-токена.

Базовая модерация AI Studio действует для модели. Отдельное правило с детектором PII в AI Studio не настраивалось. Распознавание трёх форматов PII перед записью выполняет код функций.

## Секреты Lockbox

Для деплоя запишите в `./.env` идентификаторы секретов по шаблону `./.env.example`. Значения для Cloud Functions хранятся в Lockbox под ключом `value`.

| Секрет | Переменная для ID | Что хранится под `value` |
| --- | --- | --- |
| `ydb-endpoint` | `YDB_ENDPOINT_SECRET_ID` | gRPC-адрес YDB для `YDB_ENDPOINT` |
| `ydb-database` | `YDB_DATABASE_SECRET_ID` | Путь к базе для `YDB_DATABASE` |
| `ai-studio-api-key` | `AI_STUDIO_API_KEY_SECRET_ID` | `AI_STUDIO_API_KEY` для Responses API из поллера и классификатора. |

Секрет `app-password` добавляется при настройке почтового workflow.

## Доступ в Yandex Cloud

Роли сервисного аккаунта `ai-studio-sa` в каталоге:

- `functions.functionInvoker`
- `serverless.mcpGateways.invoker`
- `lockbox.payloadViewer`
- `ai.languageModels.user`
- `ydb.editor`

Для доступа поллера к Responses API и приватному шлюзу MCP API-ключу нужны области `yc.ai.languageModels.execute` и `yc.serverless.mcpGateways.invoke`. Для работы с индексом сервисному аккаунту нужен доступ к AI Studio в каталоге проекта.

## Границы доверия

- Trusted — системные инструкции агента и конфигурация MCP-инструментов.
  В тестовом режиме `user_id` берётся из настройки `TEST_SENDER`.
- Untrusted — текст письма, история переписки и фрагменты документов,
  полученные через `file_search`. Агент использует их как данные для ответа.
