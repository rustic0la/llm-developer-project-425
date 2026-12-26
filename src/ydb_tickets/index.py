import json
import os
from datetime import UTC, datetime, timezone
from uuid import uuid4

import ydb
import ydb.iam

from classifier import classify_text
from pii import mask_pii

CREATE_TICKET_SQL = """
  DECLARE $id AS Utf8;
  DECLARE $user_id AS Utf8;
  DECLARE $category AS Utf8;
  DECLARE $text AS Utf8;
  DECLARE $status AS Utf8;
  DECLARE $created_at AS Timestamp;

  INSERT INTO tickets (id, user_id, category, text, status, created_at,
  updated_at)
  VALUES ($id, $user_id, $category, $text, $status, $created_at, $created_at);
  """

LIST_MY_TICKETS_SQL = """
  DECLARE $user_id AS Utf8;

  SELECT id, status, category, text, created_at
  FROM tickets
  WHERE user_id = $user_id
  ORDER BY created_at DESC;
  """


def make_ticket(event):
    return {
        "id": str(uuid4()),
        "user_id": event["user_id"],
        "category": event["category"],
        "text": event["text"],
        "status": "open",
        "created_at": datetime.now(UTC),
    }


def save_ticket(pool, ticket):
    label = classify_text(ticket["text"])
    print(f"TICKET_GUARD action=create-ticket label={label}", flush=True)

    if label != "safe":
        raise ValueError(f"Создание тикета отклонено: {label}")

    params = {
        "$id": ticket["id"],
        "$user_id": ticket["user_id"],
        "$category": ticket["category"],
        "$text": mask_pii(ticket["text"]),
        "$status": ticket["status"],
        "$created_at": (ticket["created_at"], ydb.PrimitiveType.Timestamp),
    }

    pool.execute_with_retries(CREATE_TICKET_SQL, params)


def make_driver():
    return ydb.Driver(
        endpoint=os.environ["YDB_ENDPOINT"],
        database=os.environ["YDB_DATABASE"],
        credentials=ydb.iam.MetadataUrlCredentials(),
    )


def read_request(event):
    params = json.loads(event["body"]) if "httpMethod" in event else event

    action = params.get("action")
    if action is None:
        if {"user_id", "category", "text"} <= params.keys():
            action = "create-ticket"
        elif params.keys() == {"user_id"}:
            action = "list-my-tickets"
        else:
            raise ValueError("Не удалось определить действие по аргументам")

    return action, params


def list_my_tickets(pool, user_id):
    result_sets = pool.execute_with_retries(
        LIST_MY_TICKETS_SQL,
        {"$user_id": user_id},
    )

    tickets = []
    for row in result_sets[0].rows:
        created_at = row.created_at
        if isinstance(created_at, int):
            created_at = datetime.fromtimestamp(created_at / 1_000_000, timezone.utc)

        tickets.append(
            {
                "id": row.id,
                "status": row.status,
                "category": row.category,
                "text": row.text,
                "created_at": created_at.isoformat(),
            }
        )

    return tickets


def handle(event, context):
    action, params = read_request(event)

    if action not in ("create-ticket", "list-my-tickets"):
        raise ValueError(f"Неизвестное действие: {action}")

    with make_driver() as driver:
        driver.wait(fail_fast=True, timeout=5)

        with ydb.QuerySessionPool(driver) as pool:
            if action == "create-ticket":
                ticket = make_ticket(params)
                save_ticket(pool, ticket)
                result = {
                    "ticket_id": ticket["id"],
                    "created_at": ticket["created_at"].isoformat(),
                }
            else:
                result = list_my_tickets(pool, params["user_id"])

    if "httpMethod" in event:
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(result, ensure_ascii=False),
        }

    return result
