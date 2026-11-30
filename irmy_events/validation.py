"""Producer-side check of an outgoing event against the registry.

Building an event from its model already validates the fields; this adds what
construction can't see: that the routing key exists, that the event is the
registry's model for that key, and that the serialized body -- what actually
goes on the wire -- validates back into that model. Producers call it before
committing their unit of work, so an event consumers would reject fails the
operation instead of being dropped downstream.
"""
from enum import Enum
from typing import Any, Union

from pydantic import BaseModel

from .registry import EVENT_REGISTRY
from .routing_keys import RoutingKeys


class OutgoingEventError(ValueError):
    """The event can't be published under this routing key."""


def validate_outgoing(routing_key: Union[RoutingKeys, str], event: BaseModel) -> dict[str, Any]:
    """Returns the JSON body to publish; raises ``OutgoingEventError`` otherwise.

    Keys whose registry entry has no single ``payload_model`` (e.g.
    ``scheduler.request``) are only checked for being registered.
    """
    value = routing_key.value if isinstance(routing_key, Enum) else routing_key
    try:
        key = RoutingKeys(value)
    except ValueError:
        raise OutgoingEventError(f"Unknown routing key {value!r}") from None

    model = EVENT_REGISTRY[key].payload_model
    if model is not None and not isinstance(event, model):
        raise OutgoingEventError(
            f"{type(event).__name__} can't be published as {value!r}, expected {model.__name__}"
        )

    body = event.model_dump(mode="json")
    if model is not None:
        try:
            model.model_validate(body)
        except ValueError as e:  # pydantic.ValidationError is a ValueError
            raise OutgoingEventError(f"Serialized {value!r} body does not validate: {e}") from e
    return body
