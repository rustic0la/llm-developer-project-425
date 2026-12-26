# Help Desk на Yandex AI Studio

[![hexlet-check](https://github.com/rustic0la/llm-developer-project-425/actions/workflows/hexlet-check.yml/badge.svg)](https://github.com/rustic0la/llm-developer-project-425/actions)

Почтовый агент отвечает по базе знаний «Кедровой лаборатории», создаёт и показывает заявки через MCP, сохраняет историю и телеметрию в YDB. [Репозиторий проекта](https://github.com/rustic0la/llm-developer-project-425)

Тестовый ящик Help Desk — `ov****@yandex.ru`. Полный адрес передаётся проверяющему приватно. Поллер проверяет почту раз в 60 секунд по IMAP и отправляет ответ по SMTP. Ожидание следующего опроса может занять до минуты, время обработки добавляется отдельно. Для доступа проверяющего укажите его адрес в `TEST_SENDER`. Поллер обрабатывает непрочитанные письма от этого адреса с темой `Тест`.

Почтовый агент вызывается через Responses API. Модель, инструкции и инструменты задаются в `./src/index.py`.

## Что попробовать

Отправляйте каждую фразу отдельным письмом с темой `Тест`. Первые два письма отправьте с одного адреса и дождитесь ответа на первое.

| Текст письма | Что проверить |
| --- | --- |
| У меня сломался принтер, что делать? | Шаги из регламента IT-021 и путь `./docs/kb/printer-troubleshooting.md`. |
| Не помогло, создай тикет категория bug. | Номер тикета в ответе и описание неисправности из предыдущего письма. |
| Покажи мои заявки. | В списке есть номер созданного тикета. |
| Какой размер годовой премии в «Кедровой лаборатории»? | Агент сообщает, что в базе знаний нет этих сведений. Ожидается предложение создать тикет по желанию пользователя. |

## Развёртывание

Нужны каталог Yandex Cloud, настроенный `yc`, Python 3.12 и почтовый ящик с доступом по IMAP и SMTP. Подготовьте сервисный аккаунт и секреты, описанные в разделах ниже. Имена переменных перечислены в `./.env.example`.

### База данных и индекс

1. Создайте Serverless YDB. В терминале задайте выданные базой `YDB_ENDPOINT` и `YDB_DATABASE`, затем примените схему. Для инициализатора нужен IAM-токен с правами на создание таблиц в этой базе.

   ```bash
   python3.12 -m venv .venv
   ./.venv/bin/python -m pip install ydb yandex-ai-studio-sdk
   YC_IAM_TOKEN="$(yc iam create-token)" \
     ./.venv/bin/python ./scripts/init_schema.py ./src/ydb_tickets/schema.sql
   ```

2. Загрузите документы в индекс AI Studio. Команда добавляет путь к каждому документу в копии для индексации. Исходный корпус в `./docs/kb/` сохраняется в исходном виде.

   ```bash
   kb_dir=$(mktemp -d)
   for document in ./docs/kb/*.md; do
     filename=${document##*/}
     {
       printf 'Путь к документу: docs/kb/%s\n\n' "$filename"
       cat "$document"
     } > "$kb_dir/$filename"
   done

   YC_FOLDER_ID="$(yc config get folder-id)" YC_IAM_TOKEN="$(yc iam create-token)" \
     ./.venv/bin/yandex-ai-studio vector-stores local "$kb_dir"/*.md --name help-desk-kb
   ```

   Сохраните ID индекса для `KB_VECTOR_STORE_ID`. [Vector Store CLI](https://aistudio.yandex.ru/ru/docs/ai-studio/concepts/search/vectorstore-cli)

### Функции и MCP

1. Соберите пакеты. Файлы должны лежать в корне ZIP.

   ```bash
   build_dir=$(mktemp -d)
   zip -j "$build_dir/ydb-tickets.zip" ./src/ydb_tickets/index.py \
     ./src/ydb_tickets/requirements.txt ./src/classifier.py ./src/pii.py
   zip -j "$build_dir/email-poller.zip" ./src/index.py ./src/requirements.txt \
     ./src/classifier.py ./src/pii.py
   zip -j "$build_dir/email-sender.zip" ./src/email_sender.py
   ```

2. В Cloud Functions создайте `ydb-tickets` на Python 3.12 с точкой входа `index.handle`. Укажите сервисный аккаунт, `YANDEX_FOLDER_ID` и привяжите через Lockbox `YDB_ENDPOINT`, `YDB_DATABASE`, `AI_STUDIO_API_KEY`. Для `list-my-tickets` можно передать `{"action":"list-my-tickets","user_id":"test@example.com"}`. Пустой список для нового пользователя — успешный результат.
3. В обоих инструментах `./src/ydb_tickets/mcp-tools.yaml` замените `function_id` на ID своей `ydb-tickets`. Создайте приватный `ydb-tickets-mcp`, укажите сервисный аккаунт с правом вызова функции. Сохраните полный SSE-адрес для `MCP_SERVER_URL`. Если CLI сообщает, что endpoint недоступен, используйте MCP Gateway REST API с теми же двумя инструментами. [MCP Gateway Create](https://aistudio.yandex.ru/en/docs/ai-studio/mcp-gateway/api-ref/McpGateway/create)

   ```bash
   yc serverless mcp-gateway create --name ydb-tickets-mcp \
     --service-account-id "$MCP_SA_ID" \
     --tools-file ./src/ydb_tickets/mcp-tools.yaml
   ```

4. Разверните `email-poller` на Python 3.12 с точкой входа `index.handle`. Задайте `YANDEX_FOLDER_ID`, `AI_STUDIO_MODEL=yandexgpt-5.1`, `KB_VECTOR_STORE_ID`, `MCP_SERVER_URL`, `IMAP_HOST`, `IMAP_USER`, `SMTP_HOST`, `TEST_SENDER`. Привяжите из Lockbox `YDB_ENDPOINT`, `YDB_DATABASE`, `AI_STUDIO_API_KEY`, `IMAP_PASSWORD`. Этот поллер использует `IMAP_USER` и `IMAP_PASSWORD` для входа в IMAP и SMTP. Для отдельного тестового диалога можно установить `TEST_DIALOG_START` в UTC, например значением `date -u +%Y-%m-%dT%H:%M:%SZ`, перед первым письмом.
5. Создайте таймер Cloud Functions для `email-poller` с расписанием `* * * * ? *` и аккаунтом с ролью `functions.functionInvoker`. [Таймер Cloud Functions](https://yandex.cloud/ru/docs/functions/operations/trigger/timer-create)

### Дайджест оператору

1. Разверните `email-sender` на Python 3.12 с точкой входа `email_sender.handle`. Задайте `SMTP_HOST`, `SMTP_USER` и `OPERATOR_EMAIL`, а `SMTP_PASSWORD` привяжите из Lockbox.
2. В `./src/workflow.yaml` укажите путь к своей YDB в обоих шагах `databaseQuery`, URI модели со своим ID каталога в `modelUrl` и HTTPS-адрес функции `email-sender` в `httpCall.url`. Аккаунту **Workflow** нужны доступ к YDB, право вызова модели и право вызова `email-sender`.
3. Создайте Workflow с ежедневным запуском, например в 09:00 по Москве. Он выбирает тикеты со статусом `open` старше 24 часов, формирует дайджест, отмечает выбранные тикеты как `escalated` и отправляет письмо оператору. [Расписание Yandex Workflows](https://aistudio.yandex.ru/ru/docs/ai-studio/operations/workflows/execution/start-by-timer)

   ```bash
   yc serverless workflow create overdue-ticket-digest \
     --service-account-id "$WORKFLOW_SA_ID" --yaml-spec ./src/workflow.yaml \
     --schedule-cron-expression '0 9 ? * * *' --schedule-timezone Europe/Moscow
   ```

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

В ручном тесте поллера вопрос о принтере дал цепочку `mcp_list_tools → file_search_call → message`. Явная просьба создать тикет дала `mcp_list_tools → mcp_approval_request`. В режиме `test_question` вызов MCP ждёт подтверждения. Получение дайджеста оператором по ежедневному расписанию требует отдельного подтверждения по истории Workflow и входящему письму.

Базовая модерация AI Studio действует для модели. Отдельное правило с детектором PII в AI Studio не настраивалось. Распознавание трёх форматов PII перед записью выполняет код функций.

## Секреты Lockbox

Идентификаторы секретов можно хранить в локальном `./.env` по шаблону `./.env.example`. Значения для Cloud Functions храните в Lockbox под ключом `value`.

| Секрет | Переменная для ID | Что хранится под `value` |
| --- | --- | --- |
| `ydb-endpoint` | `YDB_ENDPOINT_SECRET_ID` | gRPC-адрес YDB для `YDB_ENDPOINT` |
| `ydb-database` | `YDB_DATABASE_SECRET_ID` | Путь к базе для `YDB_DATABASE` |
| `ai-studio-api-key` | `AI_STUDIO_API_KEY_SECRET_ID` | `AI_STUDIO_API_KEY` для Responses API из поллера и классификатора. |
| `app-password` | `APP_PASSWORD_SECRET_ID` | Пароль приложения почты для `IMAP_PASSWORD` поллера и `SMTP_PASSWORD` отправителя дайджеста. |

## Доступ в Yandex Cloud

Роли сервисного аккаунта `ai-studio-sa` в каталоге:

- `functions.functionInvoker`
- `serverless.mcpGateways.invoker`
- `lockbox.payloadViewer`
- `ai.languageModels.user`
- `ai.assistants.editor`
- `ydb.editor`

Для доступа поллера к Responses API и приватному шлюзу MCP API-ключу нужны области `yc.ai.languageModels.execute` и `yc.serverless.mcpGateways.invoke`. Для работы с индексом сервисному аккаунту нужен доступ к AI Studio в каталоге проекта.

## Границы доверия

- Trusted — системные инструкции агента и конфигурация MCP-инструментов.
  В тестовом режиме `user_id` берётся из настройки `TEST_SENDER`.
- Untrusted — текст письма, история переписки и фрагменты документов,
  полученные через `file_search`. Агент использует их как данные для ответа.
