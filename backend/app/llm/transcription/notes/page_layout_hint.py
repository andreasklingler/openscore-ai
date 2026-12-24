"""The layout hint: what the prompt tells the AI about the systems and staves on the page.

The prompt file (`transcription/v4`) explains how to use the hint; this module only writes the
page's own data under the heading the prompt names. The hint states the systems and the staves
per system, but not the measure counts, so that comparing the measures read with the bar lines
found stays a meaningful check. See "Prompt" in docs/spec/modules/transcription.md.
"""

from app.domain.jobs.content_hash import (
    ContentHash,
    content_hash_of_bytes,
)
from app.domain.sheet.layout import (
    PageLayout,
    SystemLayout,
)
from app.domain.sheet.reading_choice import (
    ReadingChoice,
)
from app.domain.sheet.system_selection import (
    SystemToRead,
)
from app.llm.transcription.notes.reading_choice_hint import (
    reading_choice_hint,
)

LAYOUT_HINT_HEADING = "## Layout of this page"
"""The heading the prompt refers to by name; a test keeps the two in step."""


def voiced_layout_hint_from_page_layout(*, page_layout: PageLayout | None) -> str | None:
    """Write the hint of prompt `transcription/v4`, which also names the braced staves.

    Returns:
        The hint, or None when there is no layout or image analysis found no staff.
    """
    if page_layout is None or len(page_layout.systems) == 0:
        return None
    system_lines = [_system_line_with_braces(system) for system in page_layout.systems]
    return "\n".join([LAYOUT_HINT_HEADING, "", *system_lines])


def page_hint(
    *,
    page_layout: PageLayout | None,
    reading_choice: ReadingChoice | None,
    only_system: SystemToRead | None = None,
) -> str | None:
    """Join what is added to the prompt: the page's layout, the user's choice, what to read.

    Returns:
        The text, or None when there is nothing to add.
    """
    hints: list[str] = []
    layout_hint = voiced_layout_hint_from_page_layout(page_layout=page_layout)
    if layout_hint is not None:
        hints.append(layout_hint)
    if reading_choice is not None:
        hints.append(reading_choice_hint(reading_choice=reading_choice))
    if only_system is not None:
        hints.append(only_system_hint(only_system))
    return "\n\n".join(hints) or None


def voiced_layout_hint_hash(
    *,
    page_layout: PageLayout | None,
    reading_choice: ReadingChoice | None = None,
    only_system: SystemToRead | None = None,
) -> ContentHash | None:
    """Hash the added text for the stored-result key; braces and the user's choice count.

    The hash covers the text that is sent, not the whole layout or choice: two that differ only
    in what is not sent ask the AI the same question, so they share the stored answer.
    """
    hint = page_hint(
        page_layout=page_layout, reading_choice=reading_choice, only_system=only_system
    )
    if hint is None:
        return None
    return content_hash_of_bytes(hint.encode("utf-8"))


def only_system_hint(system: SystemToRead) -> str:
    """Ask for one system of the page; the others are read by other calls."""
    lines = [
        "## Read one system only",
        "",
        f"Read only system {system.system_number} of this page, counted from the top, and return "
        "only its staves. Give it `system_number` 1, whatever its place on the page. The other "
        "systems are read separately. Use the whole page for what system "
        f"{system.system_number} does not show itself: clefs, key and time signatures, part "
        "names, title, composer and date. Boxes are still relative to the whole page.",
    ]
    if system.is_last:
        lines.append(
            "If there are more systems below it than listed above, read them too, numbered 2, 3, …"
        )
    return "\n".join(lines)


def _system_line(system: SystemLayout) -> str:
    """Write one system, for example `- System 1: 4 staves`."""
    staff_noun = "staff" if system.staff_count == 1 else "staves"
    return f"- System {system.system_number}: {system.staff_count} {staff_noun}"


def _system_line_with_braces(system: SystemLayout) -> str:
    """Write one system, for example `- System 1: 3 staves, staves 2 to 3 joined by a brace`."""
    brace_texts = [
        f", staves {group.first_staff_number} to {group.last_staff_number} joined by a brace"
        for group in system.brace_groups
    ]
    return _system_line(system) + "".join(brace_texts)
