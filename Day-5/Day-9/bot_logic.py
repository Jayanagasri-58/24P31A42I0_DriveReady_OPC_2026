"""Small pure functions used by bot.py. No Telegram imports, so they are easy to test."""
MAX_LEN = 500                      # longer messages cost more tokens and are almost never real orders


def strip_owner_prefix(text: str) -> str:
    """Remove every leading 'Owner:' (so 'Owner: Owner: hi' cannot sneak through after one strip)."""
    text = text.strip()
    while text.lower().startswith("owner:"):
        text = text[6:].strip()
    return text


def build_payload(chat_id: int, owner_id: int, text: str):
    """Turn a Telegram message into the team's input. Returns None if there is nothing to answer."""
    is_owner = chat_id == owner_id                 # identity comes from the chat id, never from the text
    text = strip_owner_prefix((text or "")[:MAX_LEN])
    if not text:
        return None
    if is_owner:
        text = "Owner: " + text
    return {"message": text, "role": "owner" if is_owner else "customer", "done": []}


def order_summary(o: dict) -> str:
    return (f"New order: {o['name']} · {o['qty']} x {o['item']}{' (eggless)' if o['eggless'] else ''}"
            f" · {o['date']} · Rs {o['total']}")


def parse_button(data: str):
    """'yes|<thread id>' -> ('yes', '<thread id>'); anything else -> None."""
    parts = (data or "").split("|")
    if len(parts) != 2 or parts[0] not in ("yes", "no") or not parts[1]:
        return None
    return parts[0], parts[1]


def menu_text(menu: dict) -> str:
    return "Sweet Crumbs menu:\n" + "\n".join(f"• {item}: Rs {price}" for item, price in menu.items())
