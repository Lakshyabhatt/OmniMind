"""Handle common dependent operations without guessing numbers from model text."""
import re
from decimal import Decimal
from tools import calculate

SCALE = {"thousand": 1000, "million": 10**6, "billion": 10**9,
         "trillion": 10**12, "lakh": 10**5, "crore": 10**7}
PCT = r"(\d+(?:\.\d+)?)\s*(?:%|percent)"
FOLLOW = re.compile(
    r"(?:(?:calculate|find|what is|compute)\s+)?(?:double|triple|halve|half of|"
    + PCT + r" of)\s+(?:the )?(?:it|that|this|previous result|last result|result|previous answer|that amount)[?.!]*", re.I)
PERSON = re.compile(r"(?:/web\s+)?who (?:is|was) ([\w'’-]+(?: [\w'’-]+){1,4})[?.!]*", re.I)


def known_plan(q, history):
    if FOLLOW.fullmatch(q):
        return [["calc", q]]
    if re.search(r"\b(?:pdfs?|my|our|notes|documents?|textbooks?|files?|passages?)\b", q, re.I):
        return None
    population = re.fullmatch(
        r"(?:find|look up|get|what is)\s+(.+?\bpopulation\b.*?)\s+and\s+(?:calculate|compute|find)\s+"
        + PCT + r"(?: of (?:it|that|the population))?[?.!]*", q, re.I)
    if population and re.search(r"\b(latest|current|web|online)\b", population[1], re.I):
        return [["web", population[1].removeprefix("the ")], ["calc", population[2] + "% of population"]]
    if PERSON.fullmatch(q) and not re.search(r"\b(the|this|that|his|her|their|and|mentioned)\b", q, re.I):
        return [["web", q]]
    if re.fullmatch(r"(?:what is |what's )?(his|her|their) (?:current |estimated |latest )*net worth[?.!]*", q, re.I):
        person = PERSON.fullmatch(history[-1]["question"]) if history else None
        if not person:
            raise ValueError("Whose net worth? Please include the name.")
        return [["web", person[1] + " current estimated net worth"]]


def previous_value(answer):
    # Only accept an actual calculator result line, never an operand or a citation ID.
    lines = re.findall(r"(?m)^\[S\d+\] calc · [^\n]+\n[^\n]+ = (-?\d+(?:\.\d+)?)$", answer)
    if len(lines) != 1 or answer.startswith("Incomplete answer"):
        raise ValueError("Specify one successful calculator result.")
    return lines[0]


def population_value(text):
    # Ignore source listings, dates, ranks, and percentages.
    body = text.split("\nWeb sources")[0]
    number = r"(?<![\d.,-])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?:\s+(thousand|million|billion|trillion|lakh|crore))?(?!\w|%|[.,]\d)"
    amounts = set()
    for m in re.finditer(number, body, re.I):
        left, right = body[:m.start()], body[m.end():]
        if not (re.search(r"(?:population|home to|inhabitants)(?:\s+(?:of|is|at|was|about|an|estimated|around|approximately|roughly|stands|million))*[:\s]*$", left, re.I)
                or re.match(r"\s+(?:people|residents|inhabitants)\b", right, re.I)):
            continue
        value = Decimal(m[1].replace(",", "") + (m[2] or "")) * SCALE.get((m[3] or "").lower(), 1)
        if value >= 10000:
            amounts.add(value)
    if len(amounts) != 1:
        raise ValueError("Need one unambiguous population figure.")
    return format(amounts.pop(), "f")


def dependent(task, previous, results):
    phrase = task.strip().lower()
    pct = re.fullmatch(PCT + " of population", phrase)
    follow = FOLLOW.fullmatch(phrase)
    if not (pct or follow):
        return None
    if pct:
        if not results or not results[-1]["ok"]:
            raise ValueError("Population lookup failed.")
        raw = population_value(results[-1]["out"])
        ref = f"S{len(results)}"
    elif results:
        last = results[-1]
        if not last["ok"] or last["tool"] != "calc":
            raise ValueError("The last step has no calculator result.")
        raw = previous_value("[S1] calc · result\n" + last["out"])
        ref = f"S{len(results)}"
    else:
        raw = previous_value(previous)
        ref = "previous answer"
    percent = (pct or follow)[1]
    factor = f"*{percent}/100" if percent else ("*2" if "double" in phrase else "*3" if "triple" in phrase else "/2")
    formula = f"({raw}){factor}"
    value = calculate(formula)
    if value.startswith("Invalid"):
        raise ValueError("Unsupported calculation.")
    return f"{formula} = {value}\nInputs: {raw} from {ref}"


def biography(task, output):
    """Show a labelled extract only for an exact matching Wikipedia title."""
    person = PERSON.fullmatch(task)
    if not person or not output.startswith("I couldn't verify") or "\nWeb sources\n" not in output:
        return output
    from urllib.parse import unquote, urlsplit
    full = person[1].casefold()
    names = full.split()
    lines = output.split("\nWeb sources\n", 1)[1].splitlines()
    for header, snippet, url in zip(lines, lines[1:], lines[2:]):
        if re.sub(r"^\[\d+\] ", "", header).casefold() != full:
            continue
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != "en.wikipedia.org":
            continue
        if unquote(parts.path).replace("_", " ").casefold() != "/wiki/" + full:
            continue
        sentence = re.split(r"(?<=[.!?])(?:\s+|(?=[A-Z]))", snippet)[0]
        if not all(n in sentence.casefold().split() for n in names):
            continue
        if re.search(r"\b(is|was)\b", sentence, re.I):
            return f"Source excerpt (Gemini summary unavailable) [1]\n{sentence}\n[1] {url}"
    return output
