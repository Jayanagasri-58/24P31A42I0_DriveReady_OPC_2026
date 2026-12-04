"""Day 9 task: Sweet Crumbs meets the real world (Telegram + Google Sheets + Gmail).

Run from this folder:
  python task.py offline   # no keys needed: runs all three offline test files
  python task.py doctor    # checks your .env, bot token, Sheet and Gmail login (sends nothing, prints no secrets)
  python task.py breakit   # the break-it experiment: Sheets fails on purpose, the order must land in the CSV
  python task.py run       # starts the Telegram bot (same as: python bot.py)
In Colab/VS Code terminal use the same commands. Stop the bot with Ctrl + C.
"""
import json, os, subprocess, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

KEYS = ["GROQ_API_KEY", "TELEGRAM_BOT_TOKEN", "OWNER_CHAT_ID", "SHEET_ID",
        "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "OWNER_EMAIL"]


def offline():
    bad = 0
    for f in ("offline_check.py", "adapters_check.py", "bot_check.py"):
        print(f"\n===== {f}")
        out = subprocess.run([sys.executable, "-I", f"tests/{f}"], capture_output=True, text=True)
        lines = [l for l in out.stdout.splitlines() if l.startswith(("PASS", "FAIL", "ALL", "ERROR")) or "FAILED" in l]
        print("\n".join(lines) or out.stderr[-500:])
        bad += out.returncode != 0
    print("\nEverything passed." if not bad else f"\n{bad} test file(s) failed.")
    sys.exit(1 if bad else 0)


def doctor():
    from dotenv import load_dotenv
    load_dotenv()
    problems = 0

    def say(ok, text, fix=""):
        nonlocal problems
        problems += (not ok)
        print(("  OK    " if ok else "  FIX   ") + text + (f"\n         -> {fix}" if fix and not ok else ""))

    print("1. .env values (only 'set' or 'missing' is shown, never the value)")
    for k in KEYS:
        ok = bool(os.environ.get(k, "").strip())
        say(ok, f"{k} is set" if ok else f"{k} is MISSING", f"add {k} to .env (see .env.example)")
    cid = os.environ.get("OWNER_CHAT_ID", "")
    if cid:
        say(cid.lstrip("-").isdigit(), "OWNER_CHAT_ID is a number", "send /myid from the owner's phone and paste only the number")
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if pw:
        say(len(pw) == 16, "GMAIL_APP_PASSWORD has 16 characters", "create a new App Password and paste all 16 letters (spaces are fine)")

    print("\n2. Telegram bot token")
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if tok:
        try:
            with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getMe", timeout=15) as r:
                name = json.load(r)["result"]["username"]
            say(True, f"token works: your bot is @{name}")
        except Exception as e:
            say(False, f"Telegram refused the token ({type(e).__name__})", "InvalidToken/Unauthorized: copy the token again from BotFather, no spaces or quotes")

    print("\n3. Google Sheet")
    path = os.environ.get("GOOGLE_CREDENTIALS", "credentials.json")
    if not os.path.exists(path):
        say(False, f"{path} not found", "download the service-account JSON key and put it in this folder")
    else:
        try:
            email = json.load(open(path, encoding="utf-8")).get("client_email", "?")
            print(f"  INFO  Share your Sheet with this address as Editor: {email}")
            import gspread
            sheet = gspread.service_account(filename=path).open_by_key(os.environ["SHEET_ID"])
            head = sheet.sheet1.row_values(1)
            say(True, f"Sheet opened: '{sheet.title}'")
            from adapters import FIELDS
            say(head == FIELDS, f"heading row is {head}", f"row 1 must be exactly {FIELDS}")
        except Exception as e:
            say(False, f"could not open the Sheet ({type(e).__name__})", "SpreadsheetNotFound: share it with the client_email above as Editor; also check SHEET_ID and that Sheets + Drive APIs are enabled")

    print("\n4. Gmail login (logs in only, sends nothing)")
    try:
        import smtplib
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as s:
            s.login(os.environ["GMAIL_ADDRESS"], pw)
        say(True, "Gmail accepted the App Password")
    except Exception as e:
        if isinstance(e, smtplib.SMTPAuthenticationError):
            fix = "535: use an App Password (2-Step Verification on, personal Gmail), not your normal password"
        else:
            fix = "check your internet connection and GMAIL_ADDRESS"
        say(False, f"Gmail login failed ({type(e).__name__})", fix)

    print("\nAll good. Run: python bot.py" if not problems else f"\n{problems} thing(s) to fix, then run doctor again.")


def breakit():
    """Break-it experiment, safe version: a wrong SHEET_ID makes Sheets fail; the order must go to the CSV."""
    import logging, adapters
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    adapters.CSV_PATH = "data/breakit_orders.csv"          # keep the real orders.csv clean
    os.environ["SHEET_ID"] = "this-sheet-does-not-exist"
    adapters._sheet = None
    order = {"name": "Breakit", "item": "cupcake", "qty": 1, "date": "tomorrow", "eggless": False, "total": 80}
    where = adapters.save_order(order)
    print(f"\nResult: order saved to -> {where.upper()}  (expected CSV)")
    print(f"Look in {adapters.CSV_PATH} and read the 'Sheets failed' line above: that is what team.log records.")
    print("Now do the real version: unshare your Sheet, approve an order from Telegram, check data/orders.csv and team.log, then share it again.")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "offline":
        offline()
    elif mode == "doctor":
        doctor()
    elif mode == "breakit":
        breakit()
    elif mode == "run":
        import bot
        bot.main()
    else:
        print(__doc__)
