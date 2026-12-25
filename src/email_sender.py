import json
import os
import smtplib
from email.message import EmailMessage


def send_digest(text):
    sender = os.environ["SMTP_USER"]
    operator = os.environ["OPERATOR_EMAIL"]

    message = EmailMessage()
    message["From"] = sender
    message["To"] = operator
    message["Subject"] = "Дайджест просроченных тикетов"
    message.set_content(text)

    with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], 465, timeout=10) as smtp:
        smtp.login(sender, os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)


def handle(event, context):
    try:
        payload = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return {"statusCode": 400, "body": "Ожидается JSON"}

    digest = payload.get("digest") if isinstance(payload, dict) else None
    if not isinstance(digest, str) or not digest.strip():
        return {"statusCode": 400, "body": "Нужен непустой digest"}

    send_digest(digest)
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"sent": True}),
    }
