"""Find the whole bar of a part sheet around the place an issue points at."""

from itertools import chain

from app.domain.review.model.issues.review_issue import PartSheetPlace
from app.domain.score.basics.provenance import BoundingBox
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score


def sheet_bar_box(*, sheet_score: Score, place: PartSheetPlace) -> BoundingBox:
    """The box of the sheet's bar that holds the place; the place's own box if none does.

    A place is often one note, too little to read it against its staff.
    """
    for measure in chain.from_iterable(part.measures for part in sheet_score.parts):
        if _holds_center_of(measure=measure, place=place):
            return measure.provenance.bounding_box
    return place.bounding_box


def _holds_center_of(*, measure: Measure, place: PartSheetPlace) -> bool:
    center_x = (place.bounding_box.x0 + place.bounding_box.x1) / 2
    center_y = (place.bounding_box.y0 + place.bounding_box.y1) / 2
    box = measure.provenance.bounding_box
    is_on_page = measure.provenance.page_number == place.page_number
    return is_on_page and box.x0 <= center_x <= box.x1 and box.y0 <= center_y <= box.y1
