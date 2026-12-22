"""Invariant checks shared by the domain dataclasses.

Domain dataclasses check their invariants in `__post_init__`, so an invalid value is rejected
where it is created instead of surfacing later as a wrong export or a crashing rule check.
"""

from collections.abc import Hashable, Sequence


class InvalidDomainValueError(ValueError):
    """A domain model was created with a value that breaks one of its invariants."""


def require_int_in_range(*, field_name: str, value: int, allowed_values: range) -> None:
    """Raise `InvalidDomainValueError` unless `value` lies in `allowed_values`.

    Args:
        field_name: Name of the checked field, used in the error message.
        value: The value to check.
        allowed_values: The allowed values, e.g. `range(-2, 3)` for -2 to 2.
    """
    if value not in allowed_values:
        lowest_allowed = allowed_values[0]
        highest_allowed = allowed_values[-1]
        message = f"{field_name} must be from {lowest_allowed} to {highest_allowed}, got {value}"
        raise InvalidDomainValueError(message)


def require_at_least(*, field_name: str, value: int, minimum: int) -> None:
    """Raise `InvalidDomainValueError` if `value` is below `minimum`.

    Args:
        field_name: Name of the checked field, used in the error message.
        value: The value to check.
        minimum: The smallest allowed value.
    """
    if value < minimum:
        message = f"{field_name} must be at least {minimum}, got {value}"
        raise InvalidDomainValueError(message)


def require_fraction_of_one(*, field_name: str, value: float) -> None:
    """Raise `InvalidDomainValueError` unless `value` lies between 0 and 1, both included.

    Args:
        field_name: Name of the checked field, used in the error message.
        value: The value to check, e.g. a confidence or a relative page coordinate.
    """
    if not 0.0 <= value <= 1.0:
        message = f"{field_name} must be from 0 to 1, got {value}"
        raise InvalidDomainValueError(message)


def require_unique[T: Hashable](*, field_name: str, values: Sequence[T]) -> None:
    """Raise `InvalidDomainValueError` if any value occurs more than once.

    Args:
        field_name: Name of the checked field, used in the error message.
        values: The values that must be unique.
    """
    unique_values = set(values)
    if len(unique_values) != len(values):
        message = f"{field_name} must be unique, got {tuple(values)}"
        raise InvalidDomainValueError(message)


def require_one_value[T: Hashable](*, field_name: str, values: Sequence[T]) -> None:
    """Raise `InvalidDomainValueError` if the values are not all the same.

    Args:
        field_name: Name of the checked field, used in the error message.
        values: The values that must be equal.
    """
    if len(set(values)) > 1:
        message = f"{field_name} must all be the same, got {list(values)}"
        raise InvalidDomainValueError(message)


def require_not_empty[T](*, field_name: str, values: Sequence[T]) -> None:
    """Raise `InvalidDomainValueError` if `values` is empty.

    Args:
        field_name: Name of the checked field, used in the error message.
        values: The collection that needs at least one item.
    """
    if len(values) == 0:
        message = f"{field_name} must not be empty"
        raise InvalidDomainValueError(message)


def require_counted_from_one(*, field_name: str, numbers: Sequence[int]) -> None:
    """Require the numbers 1, 2, 3, ... in this order, without gaps or repeats.

    Raises:
        InvalidDomainValueError: If the numbers are anything else.
    """
    expected_numbers = list(range(1, len(numbers) + 1))
    if list(numbers) != expected_numbers:
        message = f"{field_name} must be 1, 2, 3, ... in order, got {list(numbers)}"
        raise InvalidDomainValueError(message)
