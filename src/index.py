import imaplib
import json
import os
import smtplib
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parseaddr
from urllib.request import Request, urlopen


def ask_ai(text):
    folder_id = os.environ["YANDEX_FOLDER_ID"]
    api_key = os.environ["AI_STUDIO_API_KEY"]

    body = {
        "model": f"gpt://{folder_id}/aliceai-llm-flash",
        "instructions": "Ты — агент службы поддержки. Отвечай кратко и по делу.",
        "input": text,
        "max_output_tokens": 400,
    }
    request = Request(
        "https://ai.api.cloud.yandex.net/v1/responses",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Api-Key {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    with urlopen(request, timeout=30) as response:
        payload = json.load(response)

    parts = [
        content["text"]
        for item in payload["output"]
        if item["type"] == "message"
        for content in item["content"]
        if content["type"] == "output_text"
    ]
    answer = "\n".join(parts).strip()
    if not answer:
        raise RuntimeError("Yandex AI Studio вернул пустой ответ")

    return answer


def fetch_bytes(imap, uid, query):
    status, parts = imap.uid("FETCH", uid, query)
    if status != "OK":
        raise RuntimeError(f"IMAP FETCH завершился со статусом {status}")

    for part in parts:
        if isinstance(part, tuple):
            return part[1]

    raise RuntimeError("IMAP не вернул данные письма")


def handler(event, context):
    test_sender = os.environ.get("TEST_SENDER", "").strip()
    if not test_sender:
        raise RuntimeError("Задай TEST_SENDER — адрес отправителя тестового письма")

    user = os.environ["IMAP_USER"]
    password = os.environ["IMAP_PASSWORD"]

    with imaplib.IMAP4_SSL(os.environ["IMAP_HOST"], 993, timeout=10) as imap:
        imap.login(user, password)

        status, _ = imap.select("INBOX")
        if status != "OK":
            raise RuntimeError("Не удалось открыть INBOX")

        status, data = imap.uid("SEARCH", None, "UNSEEN")
        if status != "OK":
            raise RuntimeError(f"IMAP SEARCH завершился со статусом {status}")

        uids = (data[0] or b"").split()
        print(f"GOT_UNSEEN={len(uids)}")

        for uid in reversed(uids):
            headers = fetch_bytes(
                imap, uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])"
            )
            header_msg = BytesParser(policy=policy.default).parsebytes(headers)
            _, sender = parseaddr(str(header_msg.get("From", "")))
            subject = str(header_msg.get("Subject", "")).strip()

            if sender.casefold() != test_sender.casefold() or subject != "Тест":
                continue

            print(f"MSG num={uid.decode('ascii')} from={sender} subject={subject}")

            raw_message = fetch_bytes(imap, uid, "(BODY.PEEK[])")
            msg = BytesParser(policy=policy.default).parsebytes(raw_message)
            body = msg.get_body(preferencelist=("plain"))
            text = body.get_content().strip() if body else ""
            if not text:
                raise RuntimeError("В тестовом письме нет текста")

            answer = ask_ai(text)
            print(f"AGENT_OK len={len(answer)}")

            reply = EmailMessage()
            reply["From"] = user
            reply["To"] = test_sender
            reply["Subject"] = f"Re: {subject}"
            if msg.get("Message-ID"):
                reply["In-Reply-To"] = msg["Message-ID"]
            reply.set_content(answer)

            with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], 465, timeout=10) as smtp:
                smtp.login(user, password)
                smtp.send_message(reply)

            print(f"SEND_OK to={test_sender}")

            status, _ = imap.uid("STORE", uid, "+FLAGS", r"(\Seen)")
            if status != "OK":
                raise RuntimeError("Ответ отправлен, но IMAP не подтвердил флаг Seen")

            return {"sent": 1}

    return {"sent": 0}
