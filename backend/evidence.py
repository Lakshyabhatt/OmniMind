import re
from datetime import date
from decimal import Decimal, localcontext

import httpx
from rules import SCALE

URL = "https://api.frankfurter.dev/v2/rate/USD/INR"
NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
USD = re.compile(rf"(?<![\w-])(?:US\$|USD\s*)\s*({NUMBER})(?:\s+({'|'.join(SCALE)}))?(?!\w|[.,]\d)", re.I)


def conversion(q, history):
    match = re.fullmatch(
        r"convert\s+(.+?)\s+(?:to|into)\s+(?:INR|Indian rupees?|rupees?)"
        r"(?:\s+using (?:the )?(?:latest|current) exchange rate)?[?.!]?", q, re.I)
    if not match:
        return None
    text = match[1]
    prior = text.lower() in ("that amount", "it", "this amount", "that", "the previous amount")
    if prior:
        answer = history[-1]["answer"] if history else ""
        if not answer.startswith("[S1] web · ") or "\n[S2]" in answer:
            raise ValueError("Specify one USD amount, for example Convert USD 100 to INR.")
        text = answer.partition("\n")[2].split("\nWeb sources")[0]
    else:
        text = re.sub(rf"^({NUMBER}(?:\s+(?:{'|'.join(SCALE)}))?)\s+(?:USD|US dollars?)$", r"USD \1", text, flags=re.I)
        if not USD.fullmatch(text):
            raise ValueError("For this conversion use one explicit USD amount, e.g. Convert USD 100 to INR.")
    amounts = {Decimal(m[1].replace(",", "")) * SCALE.get((m[2] or "").lower(), 1)
               for m in USD.finditer(text) if len(m[1]) <= 22}
    if len(amounts) != 1:
        raise ValueError("Specify one unambiguous USD amount.")
    stamp = re.search(r"\bas of ([A-Za-z]+ \d{4}|\d{4}-\d{2}-\d{2})\b", text, re.I)
    label = "Previous answer (amount not refreshed)" if prior else "User input"
    if stamp:
        label += ", " + stamp[0]
    return next(iter(amounts)), label


def fetch_rate():
    response = httpx.get(URL, timeout=10)
    response.raise_for_status()
    return response.json(parse_float=Decimal)


def checked_rate(data):
    if data.get("base") != "USD" or data.get("quote") != "INR":
        raise ValueError("Wrong currency pair.")
    day = date.fromisoformat(data["date"])
    rate = Decimal(str(data["rate"]))
    if not 0 <= (date.today() - day).days <= 7:
        raise ValueError("Rate outside the seven-day window.")
    if not rate.is_finite() or not 0 < rate < 10000 or rate.as_tuple().exponent < -12:
        raise ValueError("Invalid exchange rate.")
    return rate, day


def convert(amount, label, rate):
    with localcontext() as ctx:
        ctx.prec = 64
        return f"{label}\nUSD {amount:,f} × {rate:f} INR/USD [S1] = INR {amount * rate:,.2f}"


def routing_excerpt(task, out):
    if not re.search(r"\brouting\b", task, re.I):
        return ""
    sources = out.partition("\nWeb sources\n")[2]
    for block in re.split(r"(?m)(?=^\[\d+\] )", sources):
        lines = block.strip().splitlines()
        if len(lines) < 3 or not re.fullmatch(r"https?://\S+", lines[-1]):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", " ".join(lines[1:-1])):
            if (20 <= len(sentence) <= 500 and re.search(r"\b(OSPF|IS-IS|BGP|RIPv2|EIGRP)\b", sentence, re.I)
                    and re.search(r"\b(routing|routers?|routes?|link.state|distance.vector)\b", sentence, re.I)):
                return f"Search excerpt only (recency unverified)\n{lines[0]}\n“{sentence}”\n{lines[-1]}"
    return ""
