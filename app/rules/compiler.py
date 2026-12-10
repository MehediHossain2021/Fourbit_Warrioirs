
"""
NIGHT WATCH - English Rule Compiler
Member 2

Converts English rule text into structured conditions.
"""

import re
from copy import deepcopy


class CompilationError(Exception):
    """Raised when English rule text cannot be compiled."""
    pass


# -------------------------------------------------
# 1. Create conditions
# -------------------------------------------------

def make_condition(fact, op, value=None):
    result = {
        "fact": fact,
        "op": op
    }

    if op != "is_missing":
        result["value"] = value

    return result


# -------------------------------------------------
# 2. Parse values and lists
# -------------------------------------------------

def parse_value(value_text):
    value_text = value_text.strip()

    if (
        len(value_text) >= 2
        and value_text.startswith('"')
        and value_text.endswith('"')
    ):
        return value_text[1:-1]

    lower = value_text.lower()

    if lower == "true":
        return True

    if lower == "false":
        return False

    if lower == "null":
        return None

    if re.fullmatch(r"-?\d+", value_text):
        return int(value_text)

    return value_text


def parse_value_list(list_text):
    list_text = list_text.strip()

    if not list_text:
        return []

    values = []
    current = ""
    quoted = False

    for char in list_text:
        if char == '"':
            quoted = not quoted
            current += char

        elif char == "," and not quoted:
            if current.strip():
                values.append(parse_value(current))
            current = ""

        else:
            current += char

    if quoted:
        raise CompilationError("Unclosed quotation mark")

    if current.strip():
        values.append(parse_value(current))

    return values


def make_list_condition(fact, op, list_text):
    if op not in ("in", "not_in"):
        raise CompilationError("Invalid list operator")

    return make_condition(
        fact,
        op,
        parse_value_list(list_text)
    )


# -------------------------------------------------
# 3. Split text without breaking nested groups
# -------------------------------------------------

def split_conditions(text, separator):
    parts = []
    start = 0
    depth = 0
    quoted = False
    i = 0

    while i < len(text):
        char = text[i]

        if char == '"':
            quoted = not quoted

        elif not quoted:

            if char == "(":
                depth += 1

            elif char == ")":
                depth -= 1

            if (
                depth == 0
                and text.startswith(separator, i)
            ):
                parts.append(text[start:i].strip())

                i += len(separator)
                start = i
                continue

        i += 1

    remaining = text[start:].strip()

    if remaining:
        parts.append(remaining)

    return parts


# -------------------------------------------------
# 4. Parse individual conditions
# -------------------------------------------------

def parse_leaf(text):

    text = text.strip().rstrip(" ,.")

    s = text.lower()

    # SIM swap: N minutes ago or less
    match = re.search(
        r"(?:latest )?sim(?: card)? swap was "
        r"(\d+)\s+minutes? ago or less",
        s
    )

    if not match:
        match = re.search(
            r"sim (?:card )?was swapped "
            r"(\d+)\s+minutes? ago or less",
            s
        )

    if match:
        return make_condition(
            "f.mins_since_sim_swap",
            "lte",
            int(match.group(1))
        )

    # New payee
    if (
        "transfer to a payee" in s
        and "never paid before" in s
    ):
        return make_condition(
            "counterparty.is_new",
            "eq",
            True
        )

    # Amount: at least X / X or more
    match = re.search(
        r"amount is at least\s+(-?\d+)"
        r"(?:\s+taka)?$",
        s
    )

    if not match:
        match = re.search(
            r"amount is\s+(-?\d+)"
            r"(?:\s+taka)?\s+or more$",
            s
        )

    if match:
        return make_condition(
            "event.amount",
            "gte",
            int(match.group(1))
        )

    # Amount: more than X
    match = re.search(
        r"amount is more than\s+(-?\d+)$",
        s
    )

    if match:
        return make_condition(
            "event.amount",
            "gt",
            int(match.group(1))
        )

    # Amount: at least X (alternate wording)
    match = re.search(
        r"amount is\s+(-?\d+)\s+or more$",
        s
    )

    if match:
        return make_condition(
            "event.amount",
            "gte",
            int(match.group(1))
        )

    # Amount: less than X
    match = re.search(
        r"amount is less than\s+(-?\d+)$",
        s
    )

    if match:
        return make_condition(
            "event.amount",
            "lt",
            int(match.group(1))
        )

    # Amount: X or less
    match = re.search(
        r"amount is\s+(-?\d+)"
        r"(?:\s+taka)?\s+or less$",
        s
    )

    if match:
        return make_condition(
            "event.amount",
            "lte",
            int(match.group(1))
        )

    # Outgoing payments in a supported time window
    match = re.search(
        r"at least\s+(\d+)\s+outgoing payments?.*?"
        r"in the (\d+) minutes? before this one",
        s
    )

    if not match:
        match = re.search(
            r"(\d+)\s+or more outgoing payments?.*?"
            r"in the (\d+) minutes? before this one",
            s
        )

    if match:
        count = int(match.group(1))
        window = int(match.group(2))

        if window not in (10, 15, 20, 25, 30):
            raise CompilationError(
                "Unsupported outgoing-payment window"
            )

        return make_condition(
            f"f.out_count_{window}m",
            "gte",
            count
        )

    # Failed logins
    match = re.search(
        r"failed to log in\s+(\d+)\s+or more times?.*?"
        r"in the (\d+) minutes? before this event",
        s
    )

    if not match:
        match = re.search(
            r"failed to log in\s+at least\s+(\d+)\s+times?.*?"
            r"in the (\d+) minutes? before this event",
            s
        )

    if match:
        count = int(match.group(1))
        window = int(match.group(2))

        if window not in (20, 30, 45, 60):
            raise CompilationError(
                "Unsupported failed-login window"
            )

        return make_condition(
            f"f.failed_logins_{window}m",
            "gte",
            count
        )

    # Explicit fact keyword support
    # Example: event.amount is equal to 50000
    fact_match = re.search(
        r"((?:event|account|txn|counterparty|f)"
        r"\.[a-zA-Z0-9_.]+)\s+(.+)$",
        text,
        re.IGNORECASE
    )

    if fact_match:
        fact = fact_match.group(1)
        expression = fact_match.group(2).strip()

        return parse_explicit_operator(fact, expression)

    raise CompilationError(
        f"Unsupported condition: {text}"
    )


# -------------------------------------------------
# 5. Parse all 10 operators using explicit keywords
# -------------------------------------------------

def parse_explicit_operator(fact, expression):

    s = expression.strip()

    # is_missing
    if re.fullmatch(
        r"is missing or null",
        s,
        re.IGNORECASE
    ):
        return make_condition(fact, "is_missing")

    # contains_any
    match = re.fullmatch(
        r'contains any of these, ignoring case:\s*(.*)',
        s,
        re.IGNORECASE
    )

    if match:
        return make_condition(
            fact,
            "contains_any",
            parse_value_list(match.group(1))
        )

    # in
    match = re.fullmatch(
        r"is one of:\s*(.*)",
        s,
        re.IGNORECASE
    )

    if match:
        return make_list_condition(
            fact,
            "in",
            match.group(1)
        )

    # not_in
    match = re.fullmatch(
        r"is none of:\s*(.*)",
        s,
        re.IGNORECASE
    )

    if match:
        return make_list_condition(
            fact,
            "not_in",
            match.group(1)
        )

    # neq
    match = re.fullmatch(
        r"is not equal to\s+(.+)",
        s,
        re.IGNORECASE
    )

    if match:
        return make_condition(
            fact,
            "neq",
            parse_value(match.group(1))
        )

    # eq
    match = re.fullmatch(
        r"is equal to\s+(.+)",
        s,
        re.IGNORECASE
    )

    if match:
        return make_condition(
            fact,
            "eq",
            parse_value(match.group(1))
        )

    # gt
    match = re.fullmatch(
        r"is more than\s+(.+)",
        s,
        re.IGNORECASE
    )

    if match:
        return make_condition(
            fact,
            "gt",
            parse_value(match.group(1))
        )

    # gte
    match = re.fullmatch(
        r"is at least\s+(.+)",
        s,
        re.IGNORECASE
    )

    if match:
        return make_condition(
            fact,
            "gte",
            parse_value(match.group(1))
        )

    # lt
    match = re.fullmatch(
        r"is less than\s+(.+)",
        s,
        re.IGNORECASE
    )

    if match:
        return make_condition(
            fact,
            "lt",
            parse_value(match.group(1))
        )

    # lte
    match = re.fullmatch(
        r"is no more than\s+(.+)",
        s,
        re.IGNORECASE
    )

    if match:
        return make_condition(
            fact,
            "lte",
            parse_value(match.group(1))
        )

    raise CompilationError(
        f"Unsupported operator expression: {expression}"
    )


# -------------------------------------------------
# 6. Parse ALL, ANY and NOT
# -------------------------------------------------

def parse_condition(text, depth=1):

    if depth > 5:
        raise CompilationError(
            "Maximum nesting depth exceeded"
        )

    text = text.strip().strip(" ,.")
    lower = text.lower()

    # Remove enclosing parentheses
    if text.startswith("(") and text.endswith(")"):
        inner = text[1:-1].strip()

        if inner:
            text = inner
            lower = text.lower()

    # Spoken ALL group
    spoken_group = re.match(
        r"(?:three|two|four) things come together:",
        text,
        re.IGNORECASE
    )

    if spoken_group:
        body = text[spoken_group.end():].strip()

        parts = split_conditions(body, ", ")
        expanded = []

        for part in parts:
            part = re.sub(
                r"^(?:and|or)\s+",
                "",
                part.strip(),
                flags=re.IGNORECASE
            )

            expanded.extend(
                split_conditions(part, " and ")
            )

        return {
            "all": [
                parse_condition(part, depth + 1)
                for part in expanded
            ]
        }

    # NOT
    prefix = "it is not the case that "

    if lower.startswith(prefix):
        return {
            "not": parse_condition(
                text[len(prefix):],
                depth + 1
            )
        }

    # ANY
    if lower.startswith("either "):
        body = text[7:].strip()
        parts = split_conditions(body, " or ")

        if len(parts) < 2:
            raise CompilationError("Invalid ANY condition")

        return {
            "any": [
                parse_condition(part, depth + 1)
                for part in parts
            ]
        }

    # ALL OF THESE
    if lower.startswith("all of these:"):
        body = text.split(":", 1)[1].strip()

        parts = split_conditions(body, ", ")
        expanded = []

        for part in parts:
            part = re.sub(
                r"^(?:and|or)\s+",
                "",
                part.strip(),
                flags=re.IGNORECASE
            )

            expanded.extend(
                split_conditions(part, " and ")
            )

        return {
            "all": [
                parse_condition(part, depth + 1)
                for part in expanded
            ]
        }

    # ANY ONE OF THESE
    if lower.startswith("any one of these:"):
        body = text.split(":", 1)[1].strip()

        parts = split_conditions(body, ", ")
        expanded = []

        for part in parts:
            expanded.extend(
                split_conditions(part, " or ")
            )

        return {
            "any": [
                parse_condition(part, depth + 1)
                for part in expanded
            ]
        }

    # BOTH A AND B
    if lower.startswith("both "):
        text = text[5:].strip()

    # ALL conditions connected with AND
    parts = split_conditions(text, " and ")

    if len(parts) > 1:
        return {
            "all": [
                parse_condition(part, depth + 1)
                for part in parts
            ]
        }

    return parse_leaf(text)


# -------------------------------------------------
# 7. Extract decision and reason
# -------------------------------------------------

def parse_outcome(text):

    lower = text.lower()

    if re.search(r"\bdecline it\b", lower):
        decision = "DECLINE"

    elif re.search(r"\bhold it\b", lower):
        decision = "HOLD"

    elif re.search(r"\bapprove it\b", lower):
        decision = "APPROVE"

    else:
        raise CompilationError("Decision not found")

    reasons = {
        "account takeover": "ACCOUNT_TAKEOVER",
        "mule activity": "MULE_ACTIVITY",
        "social engineering scam": "SOCIAL_ENGINEERING_SCAM",
        "card testing": "CARD_TESTING",
        "dormant reactivation": "DORMANT_REACTIVATION",
        "no fraud reason": "NONE"
    }

    reason = None

    for phrase, code in reasons.items():
        if phrase in lower:
            reason = code
            break

    if reason is None:
        raise CompilationError("Fraud reason not found")

    freeze = "freeze the account" in lower

    return {
        "decision": decision,
        "reason": reason,
        "freeze": freeze
    }


# -------------------------------------------------
# 8. Extract condition text
# -------------------------------------------------

def extract_condition_text(text):

    lower = text.lower()

    # Condition-first wording
    if lower.startswith("if "):

        start = 3

        outcome = re.search(
            r",?\s+(?:decline it|hold it|approve it)\b",
            lower
        )

        if outcome:
            return text[start:outcome.start()].strip(" ,.")

    # Outcome-first wording
    marker = re.search(r"\bwhen\s+", lower)

    if marker:

        start = marker.end()
        end = len(text)

        end_markers = [
            "once that matches",
            "when that matches"
        ]

        for phrase in end_markers:
            found = lower.find(phrase, start)

            if found != -1:
                end = min(end, found)

        return text[start:end].strip(" ,.")

    raise CompilationError(
        "Could not locate rule condition"
    )


# -------------------------------------------------
# 9. Compile one rule
# -------------------------------------------------

def compile_one_rule(rule):

    text = rule["text"]

    condition_text = extract_condition_text(text)

    condition = parse_condition(condition_text)

    outcome = parse_outcome(text)

    lower = text.lower()

    if (
        "don't check any further rules" in lower
        or "don’t check any further rules" in lower
    ):
        stop = True

    elif "keep checking the rest" in lower:
        stop = False

    else:
        raise CompilationError(
            "Stop instruction not found"
        )

    return {
        "id": rule["id"],
        "priority": rule["priority"],
        "enabled": rule["enabled"],
        "when": condition,
        "then": outcome,
        "stop": stop
    }


# -------------------------------------------------
# 10. Compile complete ruleset
# -------------------------------------------------

def compile_rules(ruleset):

    try:
        compiled = {
            "version": ruleset["version"],
            "default": deepcopy(ruleset["default"]),
            "rules": []
        }

        for rule in ruleset["rules"]:
            compiled_rule = compile_one_rule(rule)
            compiled["rules"].append(compiled_rule)

        compiled["rules"].sort(
            key=lambda rule: (
                rule["priority"],
                rule["id"]
            )
        )

        return compiled

    except CompilationError:
        raise

    except Exception as error:
        raise CompilationError(
            "Could not compile ruleset"
        ) from error
