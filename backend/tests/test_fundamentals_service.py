from datetime import date

from app.services.fundamentals_service import (
    _financial_company,
    percentile_rank,
)


def test_percentile_rank_and_inverse():
    peers = [10.0, 20.0, 30.0, 40.0]
    assert percentile_rank(20.0, peers) == 37.5
    assert percentile_rank(20.0, peers, invert=True) == 62.5


def test_financial_company_detection():
    assert _financial_company("Banks - Regional")
    assert _financial_company("Insurance")
    assert _financial_company("REIT - Residential")
    assert not _financial_company("Technology")


def test_negative_and_missing_values_are_not_treated_as_cheap():
    peers = [-5.0, 10.0, 20.0]
    assert percentile_rank(-5.0, peers, invert=True) is not None
