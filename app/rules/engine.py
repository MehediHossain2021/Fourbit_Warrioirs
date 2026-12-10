
"""
NIGHT WATCH - Rule Evaluation Engine
Member 2

Evaluates compiled conditions against banking facts.
"""

import unicodedata


# ==================================================
# 1. MISSING VALUE
# ==================================================

MISSING = object()


# ==================================================
# 2. GET FACT VALUE
# ==================================================

def get_fact_value(facts, fact_name):
    """
    Find a fact using its keyword.

    Supports both:
    1. Flat dictionary: {"event.amount": 5000}
    2. Nested dictionary: {"event": {"amount": 5000}}
    """

    if fact_name in facts:
        return facts[fact_name]

    current = facts

    for part in fact_name.split("."):

        if not isinstance(current, dict):
            return MISSING

        if part not in current:
            return MISSING

        current = current[part]

    return current


# ==================================================
# 3. STRICT JSON TYPE CHECKING
# ==================================================

def same_json_type(a, b):
    """
    Compare JSON types strictly.

    Python considers True == 1.
    JSON considers boolean and number different.
    """

    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b)

    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return True

    return type(a) is type(b)


# ==================================================
# 4. EVALUATE ALL 10 OPERATORS
# ==================================================

def evaluate_operator(fact, operator, value=None):

    # Missing and null values
    if operator == "is_missing":
        return fact is MISSING or fact is None

    if fact is MISSING or fact is None:
        return False

    # 1. EQUAL
    if operator == "eq":

        if not same_json_type(fact, value):
            return False

        return fact == value

    # 2. NOT EQUAL
    if operator == "neq":

        if not same_json_type(fact, value):
            return False

        return fact != value

    # Numeric operators accept integer facts only.
    if operator in ("gt", "gte", "lt", "lte"):

        if isinstance(fact, bool) or not isinstance(fact, int):
            return False

        if isinstance(value, bool) or not isinstance(value, int):
            return False

        if operator == "gt":
            return fact > value

        if operator == "gte":
            return fact >= value

        if operator == "lt":
            return fact < value

        if operator == "lte":
            return fact <= value

    # 7. IN
    if operator == "in":

        if not isinstance(value, list):
            return False

        return any(
            same_json_type(fact, item) and fact == item
            for item in value
        )

    # 8. NOT IN
    if operator == "not_in":

        if not isinstance(value, list):
            return False

        return not any(
            same_json_type(fact, item) and fact == item
            for item in value
        )

    # 9. CONTAINS ANY
    if operator == "contains_any":

        if not isinstance(fact, str):
            return False

        if not isinstance(value, list):
            return False

        if not all(isinstance(item, str) for item in value):
            return False

        normalized_fact = unicodedata.normalize(
            "NFC", fact
        ).lower()

        for item in value:

            normalized_item = unicodedata.normalize(
                "NFC", item
            ).lower()

            if normalized_item in normalized_fact:
                return True

        return False

    return False


# ==================================================
# 5. EVALUATE CONDITIONS
# ==================================================

def evaluate_condition(condition, facts):

    if not isinstance(condition, dict):
        return False

    # ALL: Every condition must be true
    if "all" in condition:

        return all(
            evaluate_condition(child, facts)
            for child in condition["all"]
        )

    # ANY: At least one condition must be true
    if "any" in condition:

        return any(
            evaluate_condition(child, facts)
            for child in condition["any"]
        )

    # NOT: Reverse the result
    if "not" in condition:

        return not evaluate_condition(
            condition["not"], facts
        )

    # Normal condition
    if "fact" in condition and "op" in condition:

        fact = get_fact_value(
            facts,
            condition["fact"]
        )

        return evaluate_operator(
            fact,
            condition["op"],
            condition.get("value")
        )

    return False



# ==================================================
# 6. EVALUATE COMPLETE RULESET
# ==================================================

def evaluate_rules(compiled_ruleset, facts):
    """
    Evaluate enabled rules in priority order.

    Supports both direct and wrapped conditions.
    """

    default = compiled_ruleset.get(
        "default",
        {"decision": "APPROVE", "reason": "DEFAULT"}
    )

    decision = default.get("decision", "APPROVE")

    reason_codes = []
    default_reason = default.get("reason")

    if default_reason:
        reason_codes.append(default_reason)

    matched_rules = []
    freeze_requested = False

    # Sort rules by priority (lower number first)
    rules = sorted(
        compiled_ruleset.get("rules", []),
        key=lambda rule: (
            rule.get("priority", 0),
            rule.get("id", "")
        )
    )

    for rule in rules:

        # Skip disabled rules
        if not rule.get("enabled", True):
            continue

        # Get the condition
        condition = rule.get("when", {})

        # Support wrapped conditions
        if isinstance(condition, dict) and "condition" in condition:
            condition = condition["condition"]

        # Evaluate condition
        matched = evaluate_condition(condition, facts)

        if not matched:
            continue

        # Record matched rule
        matched_rules.append(rule.get("id"))

        outcome = rule.get("then", {})

        # Update decision
        decision = outcome.get("decision", decision)

        # Add reason code
        reason = outcome.get("reason")

        if reason and reason not in reason_codes:
            reason_codes.append(reason)

        # Check freeze request
        if (
            outcome.get("decision") == "DECLINE"
            and outcome.get("freeze", False)
        ):
            freeze_requested = True

        # Stop if requested
        if rule.get("stop", False):
            break

    return {
        "decision": decision,
        "reason_codes": reason_codes,
        "matched_rules": matched_rules,
        "freeze_requested": freeze_requested
    }
