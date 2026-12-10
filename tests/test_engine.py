
from app.rules.engine import (
    evaluate_operator,
    evaluate_condition,
    evaluate_rules,
    MISSING
)


# Test 1: Equal
def test_equal():
    assert evaluate_operator(100, "eq", 100)


# Test 2: Greater than
def test_greater_than():
    assert evaluate_operator(200, "gt", 100)


# Test 3: Greater than or equal
def test_greater_equal():
    assert evaluate_operator(100, "gte", 100)


# Test 4: Less than
def test_less_than():
    assert evaluate_operator(50, "lt", 100)


# Test 5: Less than or equal
def test_less_equal():
    assert evaluate_operator(100, "lte", 100)


# Test 6: IN
def test_in():
    assert evaluate_operator("BD", "in", ["BD", "IN"])


# Test 7: NOT IN
def test_not_in():
    assert evaluate_operator("US", "not_in", ["BD", "IN"])


# Test 8: CONTAINS ANY
def test_contains_any():
    assert evaluate_operator(
        "Suspicious Transfer",
        "contains_any",
        ["transfer"]
    )


# Test 9: IS MISSING
def test_is_missing():
    assert evaluate_operator(MISSING, "is_missing")


# Test 10: Boolean is not number
def test_boolean_number():
    assert not evaluate_operator(True, "eq", 1)


# Test 11: ALL
def test_all():
    condition = {
        "all": [
            {"fact": "amount", "op": "gte", "value": 100},
            {"fact": "country", "op": "eq", "value": "BD"}
        ]
    }

    facts = {
        "amount": 200,
        "country": "BD"
    }

    assert evaluate_condition(condition, facts)


# Test 12: ANY
def test_any():
    condition = {
        "any": [
            {"fact": "amount", "op": "gt", "value": 500},
            {"fact": "amount", "op": "lt", "value": 100}
        ]
    }

    assert evaluate_condition(condition, {"amount": 600})


# Test 13: NOT
def test_not():
    condition = {
        "not": {
            "fact": "amount",
            "op": "gt",
            "value": 500
        }
    }

    assert evaluate_condition(condition, {"amount": 100})


# Test 14: Missing fact
def test_missing_fact():
    condition = {
        "fact": "unknown",
        "op": "neq",
        "value": 10
    }

    assert not evaluate_condition(condition, {})


print("Rule Engine tests loaded successfully!")
