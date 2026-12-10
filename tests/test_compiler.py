
from app.rules.compiler import compile_rules


def test_official_night_watch_r2_example():

    ruleset = {
        "version": "R-2",
        "default": {
            "decision": "APPROVE",
            "reason": "NONE"
        },
        "rules": [
            {
                "id": "R-ATO-02",
                "priority": 10,
                "enabled": True,
                "text": (
                    "Decline it as an account takeover and "
                    "freeze the account when three things come "
                    "together: the customer's latest SIM swap "
                    "was 60 minutes ago or less, it's a transfer "
                    "to a payee this customer has never paid "
                    "before, and either the amount is at least "
                    "50000 Taka or this account already made "
                    "at least 1 outgoing payment (a transfer, "
                    "MFS cash-out, card payment or bill payment) "
                    "in the 10 minutes before this one. "
                    "Once that matches, don't check any further rules."
                )
            },
            {
                "id": "R-ATO-03",
                "priority": 20,
                "enabled": True,
                "text": (
                    "If the customer has failed to log in "
                    "2 or more times in the 45 minutes before "
                    "this event, and their SIM was swapped "
                    "60 minutes ago or less, hold it for the "
                    "analysts as an account takeover, and keep "
                    "checking the rest."
                )
            }
        ]
    }

    result = compile_rules(ruleset)

    rules = result["rules"]

    assert len(rules) == 2

    # First rule
    assert rules[0]["id"] == "R-ATO-02"
    
    print("\nACTUAL CONDITION:")
    print(repr(rules[0]["when"]))

    assert rules[0]["when"] == {
        "all": [
            {
                "fact": "f.mins_since_sim_swap",
                "op": "lte",
                "value": 60
            },
            {
                "fact": "counterparty.is_new",
                "op": "eq",
                "value": True
            },
            {
                "any": [
                    {
                        "fact": "event.amount",
                        "op": "gte",
                        "value": 50000
                    },
                    {
                        "fact": "f.out_count_10m",
                        "op": "gte",
                        "value": 1
                    }
                ]
            }
        ]
    }

    assert rules[0]["then"] == {
        "decision": "DECLINE",
        "reason": "ACCOUNT_TAKEOVER",
        "freeze": True
    }

    assert rules[0]["stop"] is True

    # Second rule
    assert rules[1]["id"] == "R-ATO-03"

    assert rules[1]["when"] == {
        "all": [
            {
                "fact": "f.failed_logins_45m",
                "op": "gte",
                "value": 2
            },
            {
                "fact": "f.mins_since_sim_swap",
                "op": "lte",
                "value": 60
            }
        ]
    }

    assert rules[1]["then"] == {
        "decision": "HOLD",
        "reason": "ACCOUNT_TAKEOVER",
        "freeze": False
    }

    assert rules[1]["stop"] is False

from app.rules.compiler import (
    parse_value,
    parse_value_list,
    make_list_condition,
    CompilationError
)


def test_parse_integer():
    assert parse_value("50000") == 50000


def test_parse_negative_integer():
    assert parse_value("-5") == -5


def test_parse_string():
    assert parse_value('"Dhaka"') == "Dhaka"


def test_parse_boolean():
    assert parse_value("true") is True
    assert parse_value("false") is False


def test_parse_null():
    assert parse_value("null") is None


def test_parse_value_list():
    assert parse_value_list(
        '"Dhaka", "Chittagong", 50000, true'
    ) == ["Dhaka", "Chittagong", 50000, True]


def test_parse_empty_list():
    assert parse_value_list("") == []


def test_make_in_condition():
    assert make_list_condition(
        "event.rail",
        "in",
        '"NPSB", "BEFTN"'
    ) == {
        "fact": "event.rail",
        "op": "in",
        "value": ["NPSB", "BEFTN"]
    }


def test_make_not_in_condition():
    assert make_list_condition(
        "event.rail",
        "not_in",
        '"RTGS", "INTERNAL"'
    ) == {
        "fact": "event.rail",
        "op": "not_in",
        "value": ["RTGS", "INTERNAL"]
    }


def test_invalid_list_operator():
    try:
        make_list_condition(
            "event.rail",
            "eq",
            '"NPSB"'
        )
        assert False, "Expected CompilationError"
    except CompilationError:
        pass
