"""The shared condition language: what validate_condition accepts and stores, and how
evaluate_condition matches."""
import pytest

from irmy_events import ConditionError, ConditionField, evaluate_condition, resolve_path, validate_condition
from irmy_events.conditions import (
    KEY_OPERATORS, LIST_OPERATORS, MAP_OPERATORS, NUMBER_OPERATORS, ORDER_OPERATORS, TEXT_OPERATORS,
    BOOLEAN_OPERATORS, ENUM_OPERATORS,
)

CATALOG = [
    ConditionField(field="alert.subject", type="text", operators=[*TEXT_OPERATORS, "regex"]),
    ConditionField(field="alert.priority", type="number", operators=NUMBER_OPERATORS),
    ConditionField(field="alert.labels", type="textList", operators=LIST_OPERATORS),
    ConditionField(field="alert.customFields", type="textMap", operators=MAP_OPERATORS,
                   keyOperators=[*KEY_OPERATORS, *ORDER_OPERATORS, "regex"]),
    ConditionField(field="alert.shouldNotify", type="boolean", operators=BOOLEAN_OPERATORS),
    ConditionField(field="incident.severity", type="enum", operators=ENUM_OPERATORS,
                   values=["critical", "high", "medium", "low"]),
]


def leaf(field, operator, value=None, key=None, cs=True):
    return {"type": "condition", "field": field, "key": key, "operator": operator, "value": value,
            "caseSensitive": cs}


def group(op, *children):
    return {"type": "group", "op": op, "children": list(children)}


def errors_of(tree):
    with pytest.raises(ConditionError) as e:
        validate_condition(tree, CATALOG)
    return e.value.errors


# -- validation ---------------------------------------------------------------

def test_stored_form_has_every_key_and_round_trips():
    sent = group("and", {"type": "condition", "field": "alert.subject", "operator": "contains", "value": "disk"},
                 {"type": "condition", "field": "alert.labels", "operator": "isEmpty"})
    stored = validate_condition(sent, CATALOG)
    assert stored["children"][0] == leaf("alert.subject", "contains", "disk")
    assert stored["children"][1] == leaf("alert.labels", "isEmpty")
    assert validate_condition(stored, CATALOG) == stored


def test_null_is_kept():
    assert validate_condition(None, CATALOG) is None


@pytest.mark.parametrize("node, needle", [
    ({**leaf("alert.subject", "eq", "x"), "case_sensitive": False}, "case_sensitive: unknown key"),
    ({**group("and", leaf("alert.subject", "eq", "x")), "conditions": []}, "conditions: unknown key"),
    (leaf("alert.unknown", "eq", "x"), "unknown field"),
    (leaf("alert.subject", "gt", "x"), "'gt' is not allowed"),
    (leaf("alert.priority", "oneOf", [1]), "'oneOf' is not allowed"),
    (leaf("alert.labels", "eq", "a"), "'eq' is not allowed"),
    (leaf("alert.labels", "regex", "a"), "'regex' is not allowed"),
    (leaf("alert.priority", "gte", "3"), "compares numbers"),
    (leaf("alert.priority", "eq", True), "is a number"),
    (leaf("alert.subject", "eq", "  "), "text value is required"),
    (leaf("alert.subject", "eq", "x" * 257), "up to 256"),
    (leaf("alert.subject", "regex", "("), "invalid regular expression"),
    (leaf("alert.subject", "isEmpty", "x"), "takes no value"),
    (leaf("alert.labels", "oneOf", "a"), "list of texts"),
    (leaf("alert.labels", "oneOf", []), "list of texts"),
    (leaf("alert.subject", "eq", "x", key="k"), "only a textMap field has keys"),
    (leaf("alert.customFields", "eq", "x"), "'eq' is not allowed for alert.customFields ("),
    (leaf("alert.customFields", "eq", "x", key="bad key"), "A-Za-z0-9_-"),
    (leaf("alert.shouldNotify", "eq", "true"), "true or false"),
    (leaf("incident.severity", "eq", "urgent"), "one of critical"),
    (group("xor", leaf("alert.subject", "eq", "x")), "and or or"),
    (group("and"), "at least one condition"),
    ({"type": "simple", "field": "Priority"}, "group or condition"),
])
def test_rejected(node, needle):
    assert any(needle in e for e in errors_of(node)), errors_of(node)


def test_every_problem_is_reported_with_its_path():
    errors = errors_of(group("and", leaf("alert.unknown", "eq", "x"), leaf("alert.priority", "gt", "a")))
    assert errors[0].startswith("condition.children[0].field")
    assert errors[1].startswith("condition.children[1].value")


def test_depth_and_width_limits():
    deep = leaf("alert.subject", "eq", "x")
    for _ in range(4):
        deep = group("and", deep)
    validate_condition(deep, CATALOG)  # 5 levels
    assert any("nest at most" in e for e in errors_of(group("and", deep)))
    assert any("up to 50" in e for e in errors_of(group("or", *[leaf("alert.subject", "eq", "x")] * 51)))


def test_keyed_values():
    validate_condition(leaf("alert.customFields", "gt", 5, key="load"), CATALOG)
    validate_condition(leaf("alert.customFields", "eq", 5, key="load"), CATALOG)
    validate_condition(leaf("alert.customFields", "exists", key="load"), CATALOG)
    assert any("compares numbers" in e for e in errors_of(leaf("alert.customFields", "gt", "5", key="load")))


# -- evaluation ---------------------------------------------------------------

ALERT = {"alert": {"subject": "Disk FULL on db-1", "priority": 2, "labels": ["prod", "db"],
                   "customFields": {"region": "eu-west-1", "load": "7", "hosts": ["canary-1", "web-2"],
                                    "flag": True, "empty": None},
                   "description": None, "shouldNotify": True}}
R = resolve_path(ALERT)


@pytest.mark.parametrize("node, expected", [
    (leaf("alert.subject", "contains", "disk", cs=False), True),
    (leaf("alert.subject", "contains", "disk"), False),
    (leaf("alert.subject", "startsWith", "Disk"), True),
    (leaf("alert.subject", "endsWith", "DB-1", cs=False), True),
    (leaf("alert.subject", "regex", r"db-\d"), True),
    (leaf("alert.subject", "regex", r"DISK", cs=False), True),
    (leaf("alert.subject", "wildcard", "disk*", cs=False), True),
    (leaf("alert.subject", "ne", "x"), True),
    (leaf("alert.description", "isEmpty"), True),
    (leaf("alert.description", "contains", "x"), False),
    (leaf("alert.description", "ne", "x"), False),
    (leaf("alert.priority", "lte", 3), True),
    (leaf("alert.priority", "gt", 2), False),
    (leaf("alert.priority", "eq", 2), True),
    (leaf("alert.labels", "oneOf", ["db", "x"]), True),
    (leaf("alert.labels", "notOneOf", ["db"]), False),
    (leaf("alert.labels", "notOneOf", ["staging"]), True),
    (leaf("alert.labels", "contains", "ro"), True),
    (leaf("alert.labels", "notContains", "ro"), False),
    (leaf("alert.labels", "isEmpty"), False),
    (leaf("alert.customFields", "isNotEmpty"), True),
    (leaf("alert.customFields", "eq", "EU-WEST-1", key="region", cs=False), True),
    (leaf("alert.customFields", "gt", 5, key="load"), True),
    (leaf("alert.customFields", "eq", 7, key="load"), True),
    (leaf("alert.customFields", "eq", "canary-1", key="hosts"), True),
    (leaf("alert.customFields", "ne", "canary-1", key="hosts"), False),
    (leaf("alert.customFields", "eq", "true", key="flag"), True),
    (leaf("alert.customFields", "exists", key="region"), True),
    (leaf("alert.customFields", "exists", key="empty"), False),
    (leaf("alert.customFields", "notExists", key="nope"), True),
    (leaf("alert.customFields", "isEmpty", key="nope"), True),
    (leaf("alert.customFields", "eq", "x", key="nope"), False),
    (leaf("alert.shouldNotify", "eq", True), True),
    (leaf("alert.missing", "eq", "x"), False),
    (group("and", leaf("alert.priority", "lte", 3), leaf("alert.labels", "oneOf", ["prod"])), True),
    (group("and", leaf("alert.priority", "lte", 3), leaf("alert.labels", "oneOf", ["qa"])), False),
    (group("or", leaf("alert.priority", "gt", 3), group("and", leaf("alert.labels", "oneOf", ["db"]))), True),
])
def test_evaluate(node, expected):
    assert evaluate_condition(node, R) is expected


def test_null_matches_everything():
    assert evaluate_condition(None, R) is True


def test_a_broken_node_does_not_match_and_does_not_raise():
    assert evaluate_condition({"type": "condition", "field": "alert.priority", "operator": "gt", "value": None}, R) is False


def test_enum_members_compare_by_value():
    from enum import Enum

    class Sev(str, Enum):
        HIGH = "high"
    assert evaluate_condition(leaf("incident.severity", "eq", "high"), resolve_path({"incident": {"severity": Sev.HIGH}}))


def test_nul_and_lone_surrogates_in_a_condition_are_stored_as_escape_text():
    from irmy_events.conditions import ConditionLeaf
    leaf = ConditionLeaf.model_validate({"type": "condition", "field": "alert.customFields", "key": "k\x00",
                                         "operator": "oneOf", "value": ["a\x00", "\ud800", "ok"]})
    assert leaf.key == "k\\u0000" and leaf.value == ["a\\u0000", "\\ud800", "ok"]
    leaf = ConditionLeaf.model_validate({"type": "condition", "field": "alert.subject",
                                         "operator": "contains", "value": "x\x00y"})
    assert leaf.value == "x\\u0000y"
    assert ConditionLeaf.model_validate({"type": "condition", "field": "alert.priority",
                                         "operator": "gte", "value": 3}).value == 3
