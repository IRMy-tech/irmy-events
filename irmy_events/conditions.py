"""The one condition language of IRMy rules: silence rules (application_management), incident
rules (incident_management) and plugin rules (plugin_management).

A condition is a tree. A group combines its children with ``and`` / ``or``; a leaf compares one
field::

    {"type": "group", "op": "and", "children": [
        {"type": "condition", "field": "alert.subject", "key": null, "operator": "contains",
         "value": "disk", "caseSensitive": false},
        {"type": "condition", "field": "service.tags", "key": "tier", "operator": "eq",
         "value": "1", "caseSensitive": true}]}

``null`` instead of a tree matches everything. Every leaf carries all five keys when stored or
returned (``key`` and ``value`` may be ``null``, ``caseSensitive`` defaults to ``true``), so a
condition read from the API can be sent back unchanged. Unknown keys are rejected.

Each service publishes the fields its rules can use as a catalog of ``ConditionField``:
the field's type decides which operators it accepts, and the catalog lists them per field.
``validate_condition`` checks a tree against such a catalog; ``evaluate_condition`` runs a
stored tree against a value resolver.
"""
from __future__ import annotations

import fnmatch
import re
from enum import Enum
from typing import Annotated, Any, Callable, Iterable, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_DEPTH = 5            # nodes nested at most this deep; the root is depth 1
MAX_CHILDREN = 50        # children of one group
MAX_VALUE_LENGTH = 256   # characters of a text value
MAX_LIST_VALUES = 50     # values of oneOf / notOneOf
MAX_FIELD_LENGTH = 128
MAX_KEY_LENGTH = 64
KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

FieldType = Literal["number", "boolean", "text", "enum", "textList", "textMap"]
Operator = Literal[
    "eq", "ne", "gt", "gte", "lt", "lte",
    "contains", "notContains", "startsWith", "endsWith", "regex", "wildcard",
    "oneOf", "notOneOf",
    "isEmpty", "isNotEmpty", "exists", "notExists",
]

# Operators by field type. A pattern operator (regex or wildcard) is added by each service.
NUMBER_OPERATORS: list[str] = ["eq", "ne", "gt", "gte", "lt", "lte"]
BOOLEAN_OPERATORS: list[str] = ["eq", "ne"]
ENUM_OPERATORS: list[str] = ["eq", "ne"]
TEXT_OPERATORS: list[str] = ["eq", "ne", "contains", "notContains", "startsWith", "endsWith", "isEmpty", "isNotEmpty"]
LIST_OPERATORS: list[str] = ["oneOf", "notOneOf", "contains", "notContains", "isEmpty", "isNotEmpty"]
MAP_OPERATORS: list[str] = ["isEmpty", "isNotEmpty"]                      # the map itself (no key)
KEY_OPERATORS: list[str] = [*TEXT_OPERATORS, "exists", "notExists"]       # one key of a map
ORDER_OPERATORS: list[str] = ["gt", "gte", "lt", "lte"]

VALUELESS_OPERATORS = frozenset({"isEmpty", "isNotEmpty", "exists", "notExists"})
LIST_VALUE_OPERATORS = frozenset({"oneOf", "notOneOf"})
TEXT_VALUE_OPERATORS = frozenset({"contains", "notContains", "startsWith", "endsWith", "regex", "wildcard"})
# Operators that hold when no item of a list matches the positive one.
_NEGATED = {"ne": "eq", "notContains": "contains", "notOneOf": "oneOf"}

ConditionValue = Union[bool, int, float, str, list[str], None]

# NUL and UTF-16 surrogates: PostgreSQL stores neither in text nor in jsonb. A valid surrogate
# pair is one code point after JSON decoding, so any surrogate left is lone.
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def _storable_text(value: str) -> str:
    return _UNSTORABLE.sub(lambda m: f"\\u{ord(m.group()):04x}", value)

_LEAF_EXAMPLE = {"type": "condition", "field": "alert.subject", "key": None, "operator": "contains",
                 "value": "disk", "caseSensitive": False}
_GROUP_EXAMPLE = {"type": "group", "op": "and", "children": [
    _LEAF_EXAMPLE,
    {"type": "condition", "field": "service.tags", "key": "tier", "operator": "eq", "value": "1",
     "caseSensitive": True},
]}


class ConditionLeaf(BaseModel):
    """One comparison of a field with a value."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [_LEAF_EXAMPLE]})

    type: Literal["condition"] = Field(description="A single comparison", examples=["condition"])
    field: str = Field(description="Field from the rule's field catalog", examples=["alert.subject"])
    key: Optional[str] = Field(None, description="Key of a `textMap` field (a tag or custom field key); "
                                                 "null for every other field and for the map as a whole",
                               examples=[None])
    operator: Operator = Field(description="Comparison; the field catalog lists the operators of each field",
                               examples=["contains"])
    value: ConditionValue = Field(None, description="Value to compare with: text, a number or a boolean as the "
                                                    "field's type needs, a list of texts for `oneOf` / "
                                                    "`notOneOf`, null for `isEmpty`, `isNotEmpty`, `exists`, "
                                                    "`notExists`", examples=["disk"])
    caseSensitive: bool = Field(True, description="Whether text comparisons respect letter case",
                                examples=[False])

    @field_validator("key", "value", mode="before")
    @classmethod
    def _storable(cls, value: Any) -> Any:
        """NUL and lone surrogates, which PostgreSQL cannot store (the condition is jsonb), are
        written out as their escape text -- the six characters `\\u0000` -- as IRMy stores
        alert and incident text, so the condition compares with what was saved."""
        if isinstance(value, str):
            return _storable_text(value)
        if isinstance(value, list):
            return [_storable_text(v) if isinstance(v, str) else v for v in value]
        return value


class ConditionGroup(BaseModel):
    """Children combined with and / or."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [_GROUP_EXAMPLE]})

    type: Literal["group"] = Field(description="A group of conditions", examples=["group"])
    op: Literal["and", "or"] = Field(description="`and`: every child matches; `or`: at least one does",
                                     examples=["and"])
    children: list["Condition"] = Field(description=f"Conditions and groups, 1 to {MAX_CHILDREN}",
                                        examples=[_GROUP_EXAMPLE["children"]])


Condition = Annotated[Union[ConditionLeaf, ConditionGroup], Field(discriminator="type")]
ConditionGroup.model_rebuild()

class ConditionField(BaseModel):
    """One entry of a field catalog."""

    field: str = Field(description="Field name to use in a condition", examples=["alert.priority"])
    type: FieldType = Field(description="`number`, `boolean`, `text`, `enum` (text with fixed values), "
                                        "`textList` or `textMap` (needs `key` for its entries)",
                            examples=["number"])
    operators: list[Operator] = Field(description="Operators allowed on the field (for a `textMap`: on the map "
                                                  "as a whole, without `key`)", examples=[NUMBER_OPERATORS])
    keyOperators: Optional[list[Operator]] = Field(None, description="`textMap` only: operators allowed on one "
                                                                     "entry, with `key`", examples=[None])
    values: Optional[list[str]] = Field(None, description="`enum` only: the allowed values",
                                        examples=[None])
    description: Optional[str] = Field(None, description="Notes on the field's values",
                                       examples=["1 (most severe) to 5"])


class ConditionError(ValueError):
    """A condition that does not fit the catalog; ``errors`` holds one message per problem."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------

def validate_condition(condition: Any, fields: Iterable[ConditionField], *, path: str = "condition") -> Optional[dict]:
    """Checks a condition against a field catalog and returns it as it is stored: every leaf with
    all of its keys. ``None`` stays ``None``. Raises ConditionError listing every problem with its path."""
    if condition is None:
        return None
    if isinstance(condition, BaseModel):
        condition = condition.model_dump(mode="json")
    catalog = {f.field: f for f in fields}
    errors: list[str] = []
    normalized = _check(condition, path, 1, catalog, errors)
    if errors:
        raise ConditionError(errors)
    return normalized


def _check(node: Any, path: str, depth: int, catalog: dict[str, ConditionField], errors: list[str]) -> Any:
    if not isinstance(node, dict):
        errors.append(f"{path}: a condition is an object")
        return node
    if depth > MAX_DEPTH:
        errors.append(f"{path}: conditions nest at most {MAX_DEPTH} levels deep")
        return node
    kind = node.get("type")
    if kind == "group":
        return _check_group(node, path, depth, catalog, errors)
    if kind == "condition":
        return _check_leaf(node, path, catalog, errors)
    errors.append(f"{path}.type: group or condition")
    return node


def _unknown_keys(node: dict, allowed: set[str], path: str, errors: list[str]) -> None:
    for name in sorted(set(node) - allowed):
        errors.append(f"{path}.{name}: unknown key")


def _check_group(node: dict, path: str, depth: int, catalog, errors: list[str]) -> dict:
    _unknown_keys(node, {"type", "op", "children"}, path, errors)
    op = node.get("op")
    if op not in ("and", "or"):
        errors.append(f"{path}.op: and or or")
    children = node.get("children")
    if not isinstance(children, list) or not children:
        errors.append(f"{path}.children: a group needs at least one condition")
        return node
    if len(children) > MAX_CHILDREN:
        errors.append(f"{path}.children: up to {MAX_CHILDREN} conditions in a group")
        return node
    return {"type": "group", "op": op,
            "children": [_check(c, f"{path}.children[{i}]", depth + 1, catalog, errors)
                         for i, c in enumerate(children)]}


def _check_leaf(node: dict, path: str, catalog: dict[str, ConditionField], errors: list[str]) -> dict:
    _unknown_keys(node, {"type", "field", "key", "operator", "value", "caseSensitive"}, path, errors)
    field, key, operator = node.get("field"), node.get("key"), node.get("operator")
    value, case_sensitive = node.get("value"), node.get("caseSensitive", True)
    out = {"type": "condition", "field": field, "key": key, "operator": operator, "value": value,
           "caseSensitive": case_sensitive}
    before = len(errors)

    if not isinstance(case_sensitive, bool):
        errors.append(f"{path}.caseSensitive: true or false")
    spec = catalog.get(field) if isinstance(field, str) else None
    if spec is None:
        errors.append(f"{path}.field: unknown field '{field}' (see the rule's field catalog)")
        return out

    if spec.type == "textMap" and key is not None:
        if not isinstance(key, str) or not KEY_PATTERN.match(key) or len(key) > MAX_KEY_LENGTH:
            errors.append(f"{path}.key: A-Za-z0-9_- up to {MAX_KEY_LENGTH} characters")
            return out
        allowed = spec.keyOperators or []
    elif key is not None:
        errors.append(f"{path}.key: only a textMap field has keys")
        return out
    else:
        allowed = spec.operators
    if operator not in allowed:
        where = f"{field} with a key" if key is not None else field
        errors.append(f"{path}.operator: '{operator}' is not allowed for {where} ({', '.join(allowed) or 'none'})")
        return out

    _check_value(spec, key is not None, operator, value, f"{path}.value", errors)
    if len(errors) == before and operator in VALUELESS_OPERATORS:
        out["value"] = None
    return out


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_text(value: Any, path: str, errors: list[str]) -> bool:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{path}: a text value is required")
        return False
    if len(value) > MAX_VALUE_LENGTH:
        errors.append(f"{path}: up to {MAX_VALUE_LENGTH} characters")
        return False
    return True


def _check_value(spec: ConditionField, keyed: bool, operator: str, value: Any, path: str, errors: list[str]) -> None:
    if operator in VALUELESS_OPERATORS:
        if value is not None:
            errors.append(f"{path}: {operator} takes no value (null)")
        return
    if operator in LIST_VALUE_OPERATORS:
        if not isinstance(value, list) or not value:
            errors.append(f"{path}: {operator} takes a list of texts")
            return
        if len(value) > MAX_LIST_VALUES:
            errors.append(f"{path}: up to {MAX_LIST_VALUES} values")
            return
        for i, item in enumerate(value):
            _check_text(item, f"{path}[{i}]", errors)
        return
    if operator in ORDER_OPERATORS:
        if not _is_number(value):
            errors.append(f"{path}: {operator} compares numbers")
        return
    if operator in TEXT_VALUE_OPERATORS:
        if _check_text(value, path, errors) and operator == "regex":
            try:
                re.compile(value)
            except re.error as exc:
                errors.append(f"{path}: invalid regular expression ({exc})")
        return
    # eq / ne
    if keyed:
        if not (_is_number(value) or isinstance(value, str)):
            errors.append(f"{path}: text or a number")
        elif isinstance(value, str):
            _check_text(value, path, errors)
        return
    if spec.type == "number":
        if not _is_number(value):
            errors.append(f"{path}: {spec.field} is a number")
    elif spec.type == "boolean":
        if not isinstance(value, bool):
            errors.append(f"{path}: {spec.field} is true or false")
    elif spec.type == "enum":
        if value not in (spec.values or []):
            errors.append(f"{path}: one of {', '.join(spec.values or [])}")
    else:
        _check_text(value, path, errors)


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------

MISSING = object()
"""What a resolver returns for a field the subject does not have."""

Resolver = Callable[[str], Any]


def evaluate_condition(condition: Optional[dict], resolve: Resolver) -> bool:
    """True when the stored condition matches. ``resolve(field)`` returns the field's value
    (MISSING or None when there is none). ``None`` matches everything. Never raises: a node
    that cannot be evaluated does not match."""
    if condition is None:
        return True
    try:
        return _eval(condition, resolve)
    except Exception:
        return False


def _eval(node: dict, resolve: Resolver) -> bool:
    if node.get("type") == "group":
        results = (_eval(child, resolve) for child in node.get("children") or [])
        return all(results) if node.get("op") == "and" else any(results)
    return _eval_leaf(node, resolve)


def _plain(value: Any) -> Any:
    return value.value if isinstance(value, Enum) else value


def _is_empty(value: Any) -> bool:
    return value is MISSING or value is None or value == "" or value == [] or value == {}


def _eval_leaf(node: dict, resolve: Resolver) -> bool:
    operator, cmp, key = node.get("operator"), node.get("value"), node.get("key")
    cs = node.get("caseSensitive", True)
    actual = _plain(resolve(node.get("field")))

    if key is not None:
        actual = actual.get(key, MISSING) if isinstance(actual, dict) else MISSING
        if operator == "exists":
            return actual is not MISSING and actual is not None
        if operator == "notExists":
            return actual is MISSING or actual is None
    if operator == "isEmpty":
        return _is_empty(actual)
    if operator == "isNotEmpty":
        return not _is_empty(actual)
    if actual is MISSING or actual is None:
        return False

    if isinstance(actual, list):
        if operator in _NEGATED:
            return not any(_eval_scalar(_plain(item), _NEGATED[operator], cmp, cs) for item in actual)
        return any(_eval_scalar(_plain(item), operator, cmp, cs) for item in actual)
    if isinstance(actual, dict):
        return False
    return _eval_scalar(actual, operator, cmp, cs)


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _text(value: Any, cs: bool) -> str:
    if isinstance(value, bool):
        value = "true" if value else "false"
    text = str(value)
    return text if cs else text.lower()


def _eval_scalar(actual: Any, operator: str, cmp: Any, cs: bool) -> bool:
    if isinstance(actual, bool):
        if operator in ("eq", "ne") and isinstance(cmp, bool):
            return (actual == cmp) == (operator == "eq")
        if operator in ("eq", "ne") and isinstance(cmp, str):  # a boolean inside a custom field
            return (_text(actual, False) == cmp.lower()) == (operator == "eq")
        return False

    if operator in ORDER_OPERATORS or (operator in ("eq", "ne") and _number(actual) is not None
                                       and _number(cmp) is not None and not isinstance(cmp, bool)):
        a, b = _number(actual), _number(cmp)
        if a is None or b is None:
            return False
        return {"eq": a == b, "ne": a != b, "gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[operator]

    if operator in LIST_VALUE_OPERATORS:
        hit = _text(actual, cs) in {_text(v, cs) for v in (cmp or [])}
        return hit if operator == "oneOf" else not hit

    a, b = _text(actual, cs), _text(cmp, cs)
    match operator:
        case "eq": return a == b
        case "ne": return a != b
        case "contains": return b in a
        case "notContains": return b not in a
        case "startsWith": return a.startswith(b)
        case "endsWith": return a.endswith(b)
        case "regex": return re.search(str(cmp), str(actual), 0 if cs else re.IGNORECASE) is not None
        case "wildcard": return fnmatch.fnmatchcase(a, b)
    return False


def resolve_path(subject: Any) -> Resolver:
    """A resolver that walks a dotted path through attributes and dict keys (pydantic events,
    ORM rows, dicts)."""
    def resolve(path: str) -> Any:
        value = subject
        for part in path.split("."):
            if value is None or value is MISSING:
                return MISSING
            value = value.get(part, MISSING) if isinstance(value, dict) else getattr(value, part, MISSING)
        return value
    return resolve
