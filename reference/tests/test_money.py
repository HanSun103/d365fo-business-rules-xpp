from decimal import Decimal as D

import pytest

from obm_reference.model import key, round_money


@pytest.mark.parametrize(
    "raw, rounded",
    [
        ("0.005", "0.01"),
        ("0.125", "0.13"),  # half to even would give 0.12
        ("0.135", "0.14"),  # half down would give 0.13
        ("2.675", "2.68"),
        ("1.0049", "1.00"),
        ("1.0051", "1.01"),
        ("-0.005", "-0.01"),  # away from zero, not towards it
        ("-0.125", "-0.13"),
        ("-2.675", "-2.68"),
        ("-1.0049", "-1.00"),
        ("0", "0.00"),
    ],
)
def test_rounding_is_half_away_from_zero(raw, rounded):
    assert round_money(D(raw)) == D(rounded)
    assert str(round_money(D(raw))) == rounded


def test_keys_ignore_case_and_surrounding_spaces():
    assert key(" Inv-26-0001 ") == key("INV-26-0001")
    assert key("") == ""
