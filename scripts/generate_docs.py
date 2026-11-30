#!/usr/bin/env python3
"""Generate the event pages of the IRMy documentation site from this library.

Writes two pages into one version folder of the documentation repository
(``websites/documentation/content/<version>/``):

- the event catalogue (``CATALOG_PAGE``) -- every plugin-subscribable event and
  every plugin-publishable command, by domain, with the actors that can cause
  each event and the SDK method of each command. The "Name" / "Published when"
  / "Effect" texts are hand-written on the site: they are read back from the
  existing page and kept; an event that is not on the page yet gets the text of
  ``EVENT_REGISTRY`` and is reported, so it can be edited by hand afterwards;
- the payload reference (``PAYLOADS_PAGE``) -- the fields of every
  subscribable event's payload model and of the objects it contains.

Run it before each documentation release, from this repository's root, with
pydantic installed (e.g. this repository's virtualenv):

    python scripts/generate_docs.py ../../websites/documentation/content/0.7.2

Then review the diff and build the site (``npm run build:preview``): the build
fails on a broken link.
"""
from __future__ import annotations

import argparse
import datetime as dt
import enum
import inspect
import re
import sys
import types
import typing
from pathlib import Path

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # this checkout, not an installed irmy_events

from irmy_events import CATEGORY_REGISTRY, EVENT_REGISTRY, EventCategory, RoutingKeys  # noqa: E402
from irmy_events.shared.actors import _ACTOR_CONTEXT_MAP  # noqa: E402

# ─── Paths and links in the documentation ────────────────────────────────────
# Paths are relative to the version folder passed on the command line; links are
# relative to the generated page, exactly as they are written into it.
#
# If a file is not found -- the script stops with "not found" for a page, or the
# site build fails on a broken link -- the documentation was reorganised (a
# folder or page was renamed or renumbered, e.g. `08-Events` became
# `09-Events`): update the paths and links below to the new file names.
CATALOG_PAGE = "08-Events/02-Event-catalog.md"
PAYLOADS_PAGE = "08-Events/03-Payloads.md"
LINKS = {
    "event_rules": "../05-Domains/08-Event-rules.md",        # from 08-Events/
    "silence_rules": "../05-Domains/05-Silence-rules.md",    # from 08-Events/
    "plugin_sdk": "../10-Development/01-Plugin-SDK.md",      # from 08-Events/
    "catalog": "./02-Event-catalog.md",                      # CATALOG_PAGE, from PAYLOADS_PAGE
    "payloads": "./03-Payloads.md",                          # PAYLOADS_PAGE, from CATALOG_PAGE
}

# Domains in the order (and with the headings) the catalogue shows them.
DOMAINS: list[tuple[EventCategory, str]] = [
    (EventCategory.ALERT, "Alert"),
    (EventCategory.APPLICATION, "Application"),
    (EventCategory.INCIDENT, "Incident"),
    (EventCategory.POSTMORTEM, "Postmortem"),
    (EventCategory.ON_CALL, "On-call"),
    (EventCategory.USER_MANAGEMENT, "User accounts"),
    (EventCategory.AUDIT, "Audit"),
    (EventCategory.SECURITY, "Security"),
]


# ─── Helpers ─────────────────────────────────────────────────────────────────
def subscribable(category: EventCategory) -> list[RoutingKeys]:
    return [k for k, m in EVENT_REGISTRY.items() if m.category is category and m.plugin_subscribable]


def publishable() -> list[RoutingKeys]:
    return [k for k, m in EVENT_REGISTRY.items() if m.plugin_publishable]


def member_name_rule(key: RoutingKeys) -> str:
    """The `RoutingKeys` member name the documentation promises: the key in upper snake case."""
    return re.sub(r"([a-z])([A-Z])", r"\1_\2", key.value).replace(".", "_").upper()


def sdk_method(key: RoutingKeys) -> str:
    """`incident.command.addActionItem` -> `incident_add_action_item` (irmy_sdk CommandPublisher)."""
    domain, _, action = key.value.split(".")
    return f"{domain}_{re.sub(r'([a-z])([A-Z])', r'\1_\2', action).lower()}"


def anchor(key: RoutingKeys) -> str:
    return key.value.replace(".", "-").lower()


def model_anchor(model: type) -> str:
    return f"model-{model.__name__.lower()}"


def heading_id(anchor_id: str) -> str:
    """An explicit heading id in the MDX comment form Docusaurus reads (`{#id}` is not
    MDX and breaks the build)."""
    return "{/* #" + anchor_id + " */}"


def code(text: str) -> str:
    return f"`{text}`"


def escape_mdx(text: str) -> str:
    """Escape what MDX would read as JSX or an expression, outside `code` spans."""
    parts = text.split("`")
    for i in range(0, len(parts), 2):  # even parts are outside backticks
        parts[i] = (parts[i].replace("{", "\\{").replace("}", "\\}")
                    .replace("<", "&lt;").replace(">", "&gt;"))
    return "`".join(parts)


def cell(text: str) -> str:
    return escape_mdx(" ".join(text.split())).replace("|", "\\|")


def first_paragraph(model: type) -> str:
    """The docstring's first paragraph, without a leading `routing.key — ` (the heading shows it)
    and with reST ``double backticks`` turned into Markdown `code`."""
    doc = inspect.getdoc(model) or ""
    if model.__doc__ is None or doc == inspect.getdoc(BaseModel):
        return ""
    text = " ".join(doc.split("\n\n")[0].split()).replace("``", "`")
    text = re.sub(r"^[a-z][A-Za-z.]*\.[A-Za-z]+ — ", "", text)
    return text[:1].upper() + text[1:]


def actor_types(model: type[BaseModel]) -> list[str]:
    field = model.model_fields.get("actorType")
    if field is None:
        return []
    args = typing.get_args(field.annotation)
    return list(args) if typing.get_origin(field.annotation) is typing.Literal else ["any"]


def nested_models(annotation: object) -> list[type[BaseModel]]:
    found: list[type[BaseModel]] = []
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        found.append(annotation)
    for arg in typing.get_args(annotation):
        found.extend(nested_models(arg))
    return found


def type_text(annotation: object) -> str:
    """A readable type for a table cell: `str or None`, `list of UserRef`, ..."""
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if annotation is type(None):
        return "null"
    if origin is typing.Annotated:
        return type_text(args[0])
    if origin in (typing.Union, types.UnionType):
        return " or ".join(type_text(a) for a in args)
    if origin is typing.Literal:
        values = ", ".join(code(str(a)) for a in args)
        return values if len(args) == 1 else f"one of {values}"
    if origin in (list, set, tuple, frozenset):
        return "list of " + (type_text(args[0]) if args else "any")
    if origin is dict:
        return f"map of {type_text(args[0])} to {type_text(args[1])}" if args else "map"
    if annotation is typing.Any:
        return "any"
    if isinstance(annotation, type):
        if issubclass(annotation, BaseModel):
            return f"[{annotation.__name__}](#{model_anchor(annotation)})"
        if issubclass(annotation, enum.Enum):
            return "one of " + ", ".join(code(str(m.value)) for m in annotation)
        if annotation is dt.datetime:
            return "datetime (ISO 8601)"
        return {str: "string", int: "integer", float: "number", bool: "boolean"}.get(annotation, annotation.__name__)
    return code(str(annotation))


def fields_table(model: type[BaseModel], skip: tuple[str, ...] = ()) -> list[str]:
    rows = ["| Field | Type | Required |", "| --- | --- | --- |"]
    for name, field in model.model_fields.items():
        if name in skip:
            continue
        note = f" — {cell(field.description)}" if field.description else ""
        rows.append(f"| `{name}` | {type_text(field.annotation)}{note} | {'yes' if field.is_required() else 'no'} |")
    return rows


def frontmatter(title: str, label: str, description: str) -> list[str]:
    return ["---", f'description: "{description}"', f"title: {title}", f"sidebar_label: {label}", "---", ""]


def generated_note() -> list[str]:
    return [
        "",
        "*Generated from `irmy-events` "
        f"{_package_version()} by `scripts/generate_docs.py` — edit the library or the script, not the tables.*",
        "",
    ]


def _package_version() -> str:
    text = (ROOT / "pyproject.toml").read_text()
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    return match.group(1) if match else "?"


# ─── Catalogue ───────────────────────────────────────────────────────────────
ROW = re.compile(r"^\| `([^`]+)`[^|]* \| (.*?) \| (.*?) \|")


def existing_texts(page: Path) -> dict[str, tuple[str, str]]:
    """`routing key -> (name, description)` from the current page's tables (first two text columns)."""
    texts: dict[str, tuple[str, str]] = {}
    for line in page.read_text().splitlines():
        match = ROW.match(line)
        if match:
            texts[match.group(1)] = (match.group(2).strip(), match.group(3).strip())
    return texts


def render_catalog(texts: dict[str, tuple[str, str]], new: list[str]) -> str:
    def text_of(key: RoutingKeys) -> tuple[str, str]:
        if key.value in texts:
            return texts[key.value]
        new.append(key.value)
        meta = EVENT_REGISTRY[key]
        return cell(meta.display_name), cell(meta.description.rstrip("."))

    out = frontmatter(
        "Event catalogue", "Event catalogue",
        "Browse platform events and plugin commands by domain, with routing keys, actors and descriptions.",
    )
    out += [
        "# Event catalogue",
        "",
        "Every event a plugin can react to, grouped by domain. The domain is also what you pick first when "
        f"creating an [event rule]({LINKS['event_rules']}). Commands — the messages plugins publish to act on the "
        "platform — are listed at the end.",
        "",
        "Internal messages used only between platform services (for example, raw webhook hand-over, scheduler "
        "triggers and maintenance jobs) are not listed.",
        "",
        "In plugin code, take a routing key from `irmy_events.RoutingKeys`: the member name is the key in upper "
        "snake case — `RoutingKeys.INCIDENT_CREATED` is `incident.created`, "
        "`RoutingKeys.APPLICATION_STATE_ALERT_LEVEL_INCREASED` is `application.state.alertLevelIncreased`. "
        "**Actors** are the `actorType` values an event can carry — who or what caused it. Each event links to "
        f"its fields in [Event payloads]({LINKS['payloads']}).",
        "",
    ]
    for category, heading in DOMAINS:
        keys = subscribable(category)
        if not keys:
            continue
        out += [f"## {heading}", "", "| Event | Name | Published when | Actors |", "| --- | --- | --- | --- |"]
        for key in keys:
            name, description = text_of(key)
            member = "" if key.name == member_name_rule(key) else f" (`RoutingKeys.{key.name}`)"
            actors = ", ".join(code(a) for a in actor_types(EVENT_REGISTRY[key].payload_model)) or "—"
            out.append(f"| `{key.value}`{member} | {name} | {description} | "
                       f"{actors} — [payload]({LINKS['payloads']}#{anchor(key)}) |")
        out.append("")

    out += [
        "## Commands",
        "",
        "Integrations publish commands through their plugin to act on the platform, with the SDK's "
        "`host_api.commands` methods; every command a plugin uses must be listed in its manifest's "
        "`published_commands`. They retain `actorType: \"plugin\"`; `actorContext` contains the integration UUID "
        "and name at publication time. The platform validates the command and announces the result with the "
        "ordinary events above. Saved actor snapshots keep earlier names after rename or deletion.",
        "",
        "| Command | Name | Effect | SDK method |",
        "| --- | --- | --- | --- |",
    ]
    for key in publishable():
        name, description = text_of(key)
        out.append(f"| `{key.value}` | {name} | {description} | `{sdk_method(key)}` |")
    out += [
        "",
        "Plugins can perform every manual incident transition (closing an incident is possible only from "
        "*investigating*, with a reason). A resolved incident is closed by the platform when its postmortem is "
        "completed. There are no postmortem commands: postmortems are managed on the platform only, and plugins "
        "just receive their events.",
    ]
    out += generated_note()
    return "\n".join(out)


# ─── Payloads ────────────────────────────────────────────────────────────────
ENVELOPE = ("actorType", "actorContext")


def render_payloads() -> str:
    out = frontmatter(
        "Event payloads", "Event payloads",
        "The fields of every event a plugin receives: actors, snapshots of the objects involved and change details.",
    )
    out += [
        "# Event payloads",
        "",
        "What a plugin's capability receives as `event` when a rule fires: an instance of the event's payload "
        "model from the open-source `irmy-events` library — `EVENT_REGISTRY[routing_key].payload_model`, whose "
        "`model_json_schema()` prints the same information as this page. The events themselves are listed in the "
        f"[event catalogue]({LINKS['catalog']}); how to write a plugin is in [Plugin SDK]({LINKS['plugin_sdk']}).",
        "",
        "Fields are written as a rule condition or a message template uses them: `incident.title`, "
        "`service.tags.team`. Identifiers inside events are strings (`event.incident.id`), while the SDK's "
        "`host_methods` take UUIDs. Secrets never appear in events. Password links (`resetUrl`, `setupUrl`) are "
        "delivered only to the built-in Email plugin, decrypted right before its handler runs; they are not "
        "condition fields.",
        "",
        f"## Actors {heading_id('actors')}",
        "",
        "Every event except the security events carries `actorType` and `actorContext` — who or what caused it. "
        "Each event lists the actor types it can carry.",
        "",
        "| `actorType` | `actorContext` |",
        "| --- | --- |",
    ]
    contexts: list[type[BaseModel]] = []
    for actor_type, model in _ACTOR_CONTEXT_MAP.items():
        contexts.append(model)
        out.append(f"| `{actor_type}` | [{model.__name__}](#{model_anchor(model)}) |")
    out += [
        "",
        "For `plugin`, `actorContext.id` is the UUID of the integration that published the command and "
        "`actorContext.name` its name at that time; an integration can recognise its own changes by it. Security "
        "events carry `principal` (who authenticated) and `requestContext` instead.",
        "",
        f"## `shouldNotify` {heading_id('shouldnotify')}",
        "",
        "Alert events carry `alert.shouldNotify`, and application state events `causedByAlert.shouldNotify`: "
        f"`false` when a [silence rule]({LINKS['silence_rules']}) decided that nobody needs to be told. A plugin "
        "capability that notifies people does nothing when it is `false`.",
        "",
    ]

    shared: dict[str, type[BaseModel]] = {}
    for model in contexts:  # the actor contexts and what they contain (RoleContext)
        _collect(model, shared)
    for category, heading in DOMAINS:
        keys = subscribable(category)
        if not keys:
            continue
        out += [f"## {heading} events", ""]
        for key in keys:
            model = EVENT_REGISTRY[key].payload_model
            actors = actor_types(model)
            out += [f"### `{key.value}` {heading_id(anchor(key))}", ""]
            summary = first_paragraph(model)
            if summary:
                out += [escape_mdx(summary), ""]
            if actors:
                out += ["Actors: " + ", ".join(code(a) for a in actors) + ".", ""]
            out += fields_table(model, skip=ENVELOPE) + [""]
            for name, field in model.model_fields.items():
                if name in ENVELOPE:
                    continue
                for nested in nested_models(field.annotation):
                    _collect(nested, shared)

    out += ["## Objects", "", "The objects the events above contain, in alphabetical order.", ""]
    for name in sorted(shared):
        model = shared[name]
        out += [f"### `{name}` {heading_id(model_anchor(model))}", ""]
        summary = first_paragraph(model)
        if summary:
            out += [escape_mdx(summary), ""]
        out += fields_table(model) + [""]
    out += generated_note()
    return "\n".join(out)


def _collect(model: type[BaseModel], shared: dict[str, type[BaseModel]]) -> None:
    if model.__name__ in shared:
        if shared[model.__name__] is not model:
            raise SystemExit(f"two different models are named {model.__name__}: anchors would clash")
        return
    shared[model.__name__] = model
    for field in model.model_fields.values():
        for nested in nested_models(field.annotation):
            _collect(nested, shared)


# ─── Main ────────────────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("version_dir", type=Path, help="documentation content folder of one version, "
                                                       "e.g. ../../websites/documentation/content/0.7.2")
    args = parser.parse_args()

    version_dir: Path = args.version_dir.resolve()
    catalog = version_dir / CATALOG_PAGE
    payloads = version_dir / PAYLOADS_PAGE
    if not catalog.is_file():
        # See "Paths and links in the documentation" above: update CATALOG_PAGE / LINKS.
        raise SystemExit(f"not found: {catalog} -- update CATALOG_PAGE (and LINKS) to the current file names")
    for name, link in LINKS.items():
        target = (catalog.parent / link).resolve()
        if not target.is_file() and target != payloads:
            # See "Paths and links in the documentation" above: update LINKS.
            raise SystemExit(f"not found: {target} -- update LINKS[{name!r}] to the current file name")

    new: list[str] = []
    catalog.write_text(render_catalog(existing_texts(catalog), new))
    payloads.write_text(render_payloads())
    print(f"wrote {catalog}")
    print(f"wrote {payloads}")
    if new:
        print("not on the catalogue page before -- check the generated Name / Published when texts:")
        for key in new:
            print(f"  {key}")


if __name__ == "__main__":
    main()
