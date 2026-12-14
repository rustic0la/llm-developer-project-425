import imaplib
import os


def handler(event, context):
    with imaplib.IMAP4_SSL(os.environ["IMAP_HOST"], 993, timeout=10) as imap:
        imap.login(os.environ["IMAP_USER"], os.environ["IMAP_PASSWORD"])

        status, _ = imap.select("INBOX", readonly=True)
        if status != "OK":
            raise RuntimeError("Не удалось открыть INBOX")

        status, data = imap.uid("SEARCH", None, "UNSEEN")
        if status != "OK":
            raise RuntimeError(f"IMAP SEARCH: {status}, {data!r}")

        return {"unread_count": len((data[0] or b"").split())}
