# Help Desk на Yandex AI Studio

[![hexlet-check](https://github.com/rustic0la/llm-developer-project-425/actions/workflows/hexlet-check.yml/badge.svg)](https://github.com/rustic0la/llm-developer-project-425/actions)

## Секреты Lockbox

Для деплоя запишите в `./.env` идентификаторы секретов по шаблону `./.env.example`. Значения для Cloud Functions хранятся в Lockbox под ключом `value`.

| Секрет | Переменная для ID | Что хранится под `value` |
| --- | --- | --- |
| `ydb-endpoint` | `YDB_ENDPOINT_SECRET_ID` | gRPC-адрес YDB для `YDB_ENDPOINT` |
| `ydb-database` | `YDB_DATABASE_SECRET_ID` | Путь к базе для `YDB_DATABASE` |
| `ai-studio-api-key` | `AI_STUDIO_API_KEY_SECRET_ID` | `AI_STUDIO_API_KEY` для прямых вызовов через SDK. При авторизации через сервисный аккаунт и metadata service секрет опционален. |

Секрет `app-password` добавляется при настройке почтового workflow.

## Доступ в Yandex Cloud

Роли сервисного аккаунта `ai-studio-sa` в каталоге:

- `functions.functionInvoker`
- `serverless.mcpGateways.invoker`
- `lockbox.payloadViewer`
- `ai.languageModels.user`
- `ydb.editor`

Агент `help-desk` настраивается в Agent Atelier. Сохраните его `agent_id`. Сервисный аккаунт используется для авторизации вызывающего компонента.

## Границы доверия

- Trusted — системные инструкции агента и конфигурация MCP-инструментов.
  В тестовом режиме `user_id` берётся из настройки `TEST_SENDER`.
- Untrusted — текст письма, история переписки и фрагменты документов,
  полученные через `file_search`. Агент использует их как данные для ответа.
