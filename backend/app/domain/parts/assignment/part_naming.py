"""Tell parts of one name apart by a number. Pure domain code without I/O."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from app.domain.parts.model.part_identity import PartIdentity


def numbered_where_names_repeat(parts: Sequence[PartIdentity]) -> tuple[PartIdentity, ...]:
    """Tell parts of one name apart: `Soprano 1`, `Soprano 2`, skipping names already taken."""
    name_counts = Counter(part.name for part in parts)
    taken_names = {part.name for part in parts}
    numbered_parts: list[PartIdentity] = []
    for part in parts:
        is_name_repeated = name_counts[part.name] > 1
        if is_name_repeated:
            numbered_name = _free_numbered_name(name=part.name, taken_names=taken_names)
            taken_names.add(numbered_name)
            numbered_parts.append(replace(part, name=numbered_name))
        else:
            numbered_parts.append(part)
    return tuple(numbered_parts)


def _free_numbered_name(*, name: str, taken_names: set[str]) -> str:
    """The name with the lowest number that no part has."""
    number = 1
    while f"{name} {number}" in taken_names:
        number += 1
    return f"{name} {number}"
