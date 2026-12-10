
from app.rules.engine import evaluate_rules


def test_priority_order():
    ruleset = {
        "default": {"decision": "APPROVE", "reason": "DEFAULT"},
        "rules": [
            {
                "id": "RULE_2",
                "priority": 2,
                "enabled": True,
                "when": {"condition": {
                    "fact": "event.amount",
                    "op": "gt",
                    "value": 100
                }},
                "then": {"decision": "DECLINE", "reason": "HIGH_AMOUNT"},
                "stop": True
            },
            {
                "id": "RULE_1",
                "priority": 1,
                "enabled": True,
                "when": {"condition": {
                    "fact": "event.amount",
                    "op": "gt",
                    "value": 100
                }},
                "then": {"decision": "HOLD", "reason": "CHECK_AMOUNT"},
                "stop": False
            }
        ]
    }

    result = evaluate_rules(
        ruleset,
        {"event": {"amount": 500}}
    )

    assert result["matched_rules"][0] == "RULE_1"


def test_disabled_rule_is_skipped():
    ruleset = {
        "default": {"decision": "APPROVE", "reason": "DEFAULT"},
        "rules": [
            {
                "id": "DISABLED_RULE",
                "priority": 1,
                "enabled": False,
                "when": {"condition": {
                    "fact": "event.amount",
                    "op": "gt",
                    "value": 100
                }},
                "then": {"decision": "DECLINE", "reason": "TEST"},
                "stop": True
            }
        ]
    }

    result = evaluate_rules(
        ruleset,
        {"event": {"amount": 500}}
    )

    assert "DISABLED_RULE" not in result["matched_rules"]


def test_default_decision():
    ruleset = {
        "default": {"decision": "APPROVE", "reason": "DEFAULT"},
        "rules": []
    }

    result = evaluate_rules(ruleset, {})

    assert result["decision"] == "APPROVE"


def test_stop_rule():
    ruleset = {
        "default": {"decision": "APPROVE", "reason": "DEFAULT"},
        "rules": [
            {
                "id": "STOP_RULE",
                "priority": 1,
                "enabled": True,
                "when": {"condition": {
                    "fact": "event.amount",
                    "op": "gt",
                    "value": 100
                }},
                "then": {"decision": "DECLINE", "reason": "STOP_TEST"},
                "stop": True
            },
            {
                "id": "SECOND_RULE",
                "priority": 2,
                "enabled": True,
                "when": {"condition": {
                    "fact": "event.amount",
                    "op": "gt",
                    "value": 100
                }},
                "then": {"decision": "HOLD", "reason": "SECOND_TEST"},
                "stop": False
            }
        ]
    }

    result = evaluate_rules(
        ruleset,
        {"event": {"amount": 500}}
    )

    assert result["matched_rules"] == ["STOP_RULE"]
