"""The real-world connections: Google Sheets (records) and Gmail (invoice copy).
Nothing here imports LangChain or LangGraph, so it can be tested on its own.
The agents call save_order() and send_email() exactly as before; only the inside changed."""
import csv, logging, os, smtplib
from email.message import EmailMessage

log = logging.getLogger("team")

FIELDS = ["name", "item", "qty", "date", "eggless", "total"]     # keep the Sheet's heading row identical
CSV_PATH = "data/orders.csv"
_sheet = None


def save_order_csv(order: dict, path: str = None) -> None:
    """Day 8 storage, now the backup: append one approved order to a local file."""
    path = path or CSV_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    is_new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if is_new:
            writer.writeheader()
        writer.writerow(order)


def get_sheet():
    """Sign in as the service account the first time it is needed (not at import time)."""
    global _sheet
    if _sheet is None:
        import gspread
        gc = gspread.service_account(filename=os.environ.get("GOOGLE_CREDENTIALS", "credentials.json"))
        _sheet = gc.open_by_key(os.environ["SHEET_ID"]).sheet1
    return _sheet


def save_order(order: dict) -> str:
    """Google Sheets first; if anything fails, save to the CSV file so an approved order is never lost.
    Returns "sheet" or "csv" (handy for tests and the break-it experiment)."""
    global _sheet
    row = [order[k] for k in FIELDS]
    try:
        get_sheet().append_row(row)
        log.info("sheets: row added for %s", order["name"])
        return "sheet"
    except Exception:
        _sheet = None                              # reconnect next time (e.g. after the sheet is shared again)
        log.exception("Sheets failed; saved to CSV instead")
        save_order_csv(order)
        return "csv"


def send_email(to: str, subject: str, body: str) -> bool:
    """Send one plain-text email through Gmail. Never raises: the order is already saved."""
    try:
        if not to:
            raise ValueError("no recipient (OWNER_EMAIL is empty)")
        sender = os.environ["GMAIL_ADDRESS"]
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = sender, to, subject
        msg.set_content(body)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
            server.login(sender, os.environ["GMAIL_APP_PASSWORD"].replace(" ", ""))
            server.send_message(msg)
        log.info("gmail: sent '%s'", subject)
        return True
    except Exception:
        log.exception("Email failed")
        return False
