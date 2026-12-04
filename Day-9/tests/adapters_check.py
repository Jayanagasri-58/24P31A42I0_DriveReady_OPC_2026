"""Tests the Google Sheets and Gmail adapters with stand-in libraries. No internet, no keys.
Run from the Day-9 folder:  python tests/adapters_check.py"""
import os, sys, types, tempfile, csv
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

fails = 0
def check(label, ok):
    global fails
    print(("PASS " if ok else "FAIL ") + label); fails += (not ok)

# ---- stand-in gspread
class FakeSheet:
    def __init__(self): self.rows, self.down = [], False
    def append_row(self, row):
        if self.down: raise RuntimeError("APIError 403: not shared")
        self.rows.append(row)
SHEET = FakeSheet()
fake = types.ModuleType("gspread"); fake.opened = 0
def service_account(filename): return types.SimpleNamespace(open_by_key=lambda k: opened(k))
def opened(key):
    fake.opened += 1
    if key == "BAD": raise RuntimeError("SpreadsheetNotFound")
    return types.SimpleNamespace(sheet1=SHEET)
fake.service_account = service_account
sys.modules["gspread"] = fake

# ---- stand-in smtplib
import smtplib
SENT = []
class FakeSMTP:
    def __init__(self, host, port, timeout=None): self.host, self.port = host, port
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def login(self, u, p): SENT.append(("login", u, p))
    def send_message(self, m): SENT.append(("send", m["To"], m["Subject"], m.get_content()))
smtplib.SMTP_SSL = FakeSMTP

import adapters
tmp = tempfile.mkdtemp()
adapters.CSV_PATH = os.path.join(tmp, "orders.csv")
order = {"name": "Ravi", "item": "plum cake", "qty": 2, "date": "24 Dec", "eggless": True, "total": 1000}
os.environ.update(SHEET_ID="GOOD", GMAIL_ADDRESS="me@gmail.com", GMAIL_APP_PASSWORD="abcd efgh ijkl mnop", OWNER_EMAIL="owner@gmail.com")

check("sheet works: row goes to the sheet", adapters.save_order(order) == "sheet" and SHEET.rows == [["Ravi", "plum cake", 2, "24 Dec", True, 1000]])
check("row order matches the Sheet headings", adapters.FIELDS == ["name", "item", "qty", "date", "eggless", "total"])
check("no CSV file when the sheet works", not os.path.exists(adapters.CSV_PATH))
adapters.save_order(order)
check("signs in only once (cached)", fake.opened == 1)

SHEET.down = True                                     # break-it: sheet unshared
check("sheet down: order falls back to CSV", adapters.save_order({**order, "name": "Sravani"}) == "csv")
rows = list(csv.DictReader(open(adapters.CSV_PATH, encoding="utf-8")))
check("CSV has header and the order", len(rows) == 1 and rows[0]["name"] == "Sravani" and rows[0]["total"] == "1000")
SHEET.down = False                                    # shared again
check("sheet shared again: back to the sheet without restart", adapters.save_order(order) == "sheet")

os.environ["SHEET_ID"] = "BAD"; adapters._sheet = None   # wrong sheet / not shared at sign-in
check("SpreadsheetNotFound: falls back to CSV, no crash", adapters.save_order({**order, "name": "Asha"}) == "csv")
del os.environ["SHEET_ID"]; adapters._sheet = None
check("missing SHEET_ID: falls back to CSV, no crash", adapters.save_order({**order, "name": "Kiran"}) == "csv")
check("three fallback orders in the CSV, none lost", [r["name"] for r in csv.DictReader(open(adapters.CSV_PATH, encoding="utf-8"))] == ["Sravani", "Asha", "Kiran"])

# ---- email
check("email sent", adapters.send_email("owner@gmail.com", "Invoice: Ravi", "Total: Rs 1000") is True)
check("spaces in the App Password are removed", ("login", "me@gmail.com", "abcdefghijklmnop") in SENT)
check("email has the right recipient and subject", any(x[0] == "send" and x[1] == "owner@gmail.com" and x[2] == "Invoice: Ravi" for x in SENT))
check("empty recipient: no crash, returns False", adapters.send_email("", "s", "b") is False)
del os.environ["GMAIL_APP_PASSWORD"]
check("missing App Password: no crash, returns False", adapters.send_email("owner@gmail.com", "s", "b") is False)
def boom(*a, **k): raise smtplib.SMTPAuthenticationError(535, b"bad credentials")
smtplib.SMTP_SSL = boom; os.environ["GMAIL_APP_PASSWORD"] = "x"
check("535 login error: no crash, returns False", adapters.send_email("owner@gmail.com", "s", "b") is False)

print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
