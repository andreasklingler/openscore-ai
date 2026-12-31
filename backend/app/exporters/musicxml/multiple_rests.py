"""Print runs of rest bars as one bar with their number.

MusicXML says this with a `multiple-rest` in the first bar of the run. The other bars stay in
the file, and the engraver leaves them out of the drawing.
"""

from collections.abc import Sequence
from xml.etree import ElementTree

from app.domain.score.derived.long_rests import LongRest


def musicxml_with_long_rests(*, musicxml: bytes, long_rests: Sequence[LongRest]) -> bytes:
    """Mark the first bar of each long rest with the number of bars it stands for.

    Args:
        musicxml: A file written by our exporter, with our measure ids.
        long_rests: The runs to combine.

    Returns:
        The MusicXML file, UTF-8 encoded.
    """
    # S314 warns about parsing untrusted XML. These are the bytes we just wrote ourselves.
    root = ElementTree.fromstring(musicxml)  # noqa: S314
    measures_by_id = {measure.get("id"): measure for measure in root.iter("measure")}
    for long_rest in long_rests:
        measure = measures_by_id[long_rest.first_measure_id]
        _add_multiple_rest(measure=measure, bar_count=long_rest.bar_count)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def _add_multiple_rest(*, measure: ElementTree.Element, bar_count: int) -> None:
    """Put the number into the bar's attributes, which stand before its first note."""
    attributes = measure.find("attributes")
    if attributes is None:
        attributes = ElementTree.Element("attributes")
        has_print_element = measure.find("print") is not None
        position = 1 if has_print_element else 0
        measure.insert(position, attributes)
    measure_style = ElementTree.SubElement(attributes, "measure-style")
    ElementTree.SubElement(measure_style, "multiple-rest").text = str(bar_count)
