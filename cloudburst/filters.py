"""Parses --exclude filters and decides whether a Resource should be skipped."""

import re
from dataclasses import dataclass
from typing import List

from cloudburst.services.base import Resource


@dataclass
class ExcludeFilter:
    kind: str  # "tag" | "id" | "name"
    key: str = ""  # only used for kind == "tag"
    value: str = ""


def parse_exclude(raw: str) -> ExcludeFilter:
    """Parse one --exclude argument.

    Formats:
        tag:Key=Value
        id:<exact-resource-id>
        name:<regex>
    """
    if raw.startswith("tag:"):
        body = raw[len("tag:"):]
        if "=" not in body:
            raise ValueError(f"Invalid tag filter (expected tag:Key=Value): {raw}")
        key, value = body.split("=", 1)
        return ExcludeFilter(kind="tag", key=key, value=value)
    if raw.startswith("id:"):
        return ExcludeFilter(kind="id", value=raw[len("id:"):])
    if raw.startswith("name:"):
        return ExcludeFilter(kind="name", value=raw[len("name:"):])
    raise ValueError(f"Unrecognized --exclude filter: {raw!r}")


DEFAULT_EXCLUDE_TAG_KEY = "cloudburst-exclude"
DEFAULT_EXCLUDE_TAG_VALUE = "true"


def is_excluded(resource: Resource, filters: List[ExcludeFilter]) -> bool:
    # Built-in tag-based exclusion always applies, regardless of --exclude flags.
    if resource.tags.get(DEFAULT_EXCLUDE_TAG_KEY, "").lower() == DEFAULT_EXCLUDE_TAG_VALUE:
        return True

    for f in filters:
        if f.kind == "id" and resource.resource_id == f.value:
            return True
        if f.kind == "name" and resource.name and re.search(f.value, resource.name):
            return True
        if f.kind == "tag" and resource.tags.get(f.key) == f.value:
            return True
    return False
