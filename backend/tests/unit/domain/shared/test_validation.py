import pytest

from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_counted_from_one,
)


@pytest.mark.parametrize("numbers", [[], [1], [1, 2, 3]])
def test_numbers_counted_from_one_are_accepted(numbers: list[int]) -> None:
    require_counted_from_one(field_name="staff numbers", numbers=numbers)


@pytest.mark.parametrize("numbers", [[2], [1, 3], [1, 1], [2, 1], [0, 1]])
def test_gaps_repeats_and_wrong_order_are_rejected(numbers: list[int]) -> None:
    with pytest.raises(InvalidDomainValueError, match="staff numbers must be 1, 2, 3"):
        require_counted_from_one(field_name="staff numbers", numbers=numbers)
