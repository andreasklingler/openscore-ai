"""Make a slightly wrong box from the AI usable, so it does not cost a whole page.

A box only says where to highlight an element in review, while rejecting it rejects the whole
paid answer of the page. So before the answer is validated, corners in the wrong order are
swapped, coordinates off the page are moved onto it, and a box without width or height gets a
minimal one. The output models stay strict.

A repaired box is not marked: one that lay far off the page highlights the wrong place in review.
"""

import logging

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError

logger = logging.getLogger(__name__)

PAGE_START = 0.0
PAGE_END = 1.0
MINIMUM_BOX_SIDE = 0.001
"""A thousandth of the page: the side given to a box that has none."""
BOX_KEY = "box"

_JSON_VALUE_ADAPTER: TypeAdapter[JsonValue] = TypeAdapter(JsonValue)


class _BoxCorners(BaseModel):
    """The four coordinates of a box as the AI wrote them, not yet checked."""

    model_config = ConfigDict(extra="forbid", strict=True)

    x0: float
    y0: float
    x1: float
    y1: float


def output_text_with_repaired_boxes(output_text: str) -> str:
    """Return the AI's JSON answer with every impossible box repaired.

    Text that is not JSON, or has nothing to repair, is returned as it is.
    """
    try:
        answer = _JSON_VALUE_ADAPTER.validate_json(output_text)
    except ValidationError:
        return output_text
    repaired_answer = _with_repaired_boxes(answer)
    if repaired_answer == answer:
        return output_text
    logger.warning("Repaired impossible boxes in the AI output")
    return _JSON_VALUE_ADAPTER.dump_json(repaired_answer).decode()


def _with_repaired_boxes(value: JsonValue) -> JsonValue:
    if isinstance(value, list):
        return [_with_repaired_boxes(item) for item in value]
    if isinstance(value, dict):
        return {
            key: _repaired_box(item) if key == BOX_KEY else _with_repaired_boxes(item)
            for key, item in value.items()
        }
    return value


def _repaired_box(raw_box: JsonValue) -> JsonValue:
    """Order the corners and keep the box on the page, with a positive width and height.

    Anything that is not exactly four numbers is left for the output model to reject.
    """
    try:
        corners = _BoxCorners.model_validate(raw_box)
    except ValidationError:
        return raw_box
    left, right = _repaired_side(first_coordinate=corners.x0, second_coordinate=corners.x1)
    top, bottom = _repaired_side(first_coordinate=corners.y0, second_coordinate=corners.y1)
    return {"x0": left, "y0": top, "x1": right, "y1": bottom}


def _repaired_side(*, first_coordinate: float, second_coordinate: float) -> tuple[float, float]:
    """Order one side's two coordinates, keep them on the page and apart from each other."""
    start, end = sorted((_on_page(first_coordinate), _on_page(second_coordinate)))
    if start < end:
        return start, end
    widened_start = min(start, PAGE_END - MINIMUM_BOX_SIDE)
    return widened_start, widened_start + MINIMUM_BOX_SIDE


def _on_page(coordinate: float) -> float:
    return min(max(coordinate, PAGE_START), PAGE_END)
