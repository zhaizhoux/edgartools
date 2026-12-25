"""Regression tests for GH #2236: FactQuery.as_of() must accept ISO date strings.

GitHub Issue: https://github.com/dgunning/edgartools/issues/2236

Offline: uses in-memory facts and the local trimmed Kraft Heinz companyfacts fixture.
"""
import json
from datetime import date, datetime
from pathlib import Path

import pytest

from edgar.entity.models import FinancialFact
from edgar.entity.parser import EntityFactsParser
from edgar.entity.query import FactQuery
from edgar.exceptions import InvalidDateError

pytestmark = pytest.mark.fast

KHC_COMPANY_FACTS = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "entity"
    / "statements_as_of"
    / "khc_income_companyfacts.json"
)


def _fact(value: float, filing_date: date, accession: str) -> FinancialFact:
    return FinancialFact(
        concept="us-gaap:OperatingIncomeLoss",
        taxonomy="us-gaap",
        label="Operating Income (Loss)",
        value=value,
        numeric_value=value,
        unit="USD",
        period_start=date(2018, 1, 1),
        period_end=date(2018, 12, 31),
        period_type="duration",
        filing_date=filing_date,
        form_type="10-K",
        accession=accession,
    )


def test_query_as_of_accepts_iso_string_and_matches_date():
    facts = [
        _fact(100.0, date(2019, 2, 16), "0001637459-19-000010"),
        _fact(90.0, date(2019, 6, 7), "0001637459-19-000049"),
    ]
    by_str = FactQuery(facts, indices={}).as_of("2019-05-07").execute()
    by_date = FactQuery(facts, indices={}).as_of(date(2019, 5, 7)).execute()
    by_dt = FactQuery(facts, indices={}).as_of(datetime(2019, 5, 7, 15, 30)).execute()
    by_padded = FactQuery(facts, indices={}).as_of(" 2019-05-07 ").execute()

    assert [f.value for f in by_str] == [100.0]
    assert [f.value for f in by_str] == [f.value for f in by_date]
    assert [f.value for f in by_dt] == [100.0]
    assert [f.value for f in by_padded] == [100.0]


def test_query_as_of_string_on_khc_fixture_matches_date_dataframe():
    facts = EntityFactsParser.parse_company_facts(json.loads(KHC_COMPANY_FACTS.read_text("utf-8")))
    df_str = facts.query().by_concept("NetIncomeLoss").as_of("2019-05-07").to_dataframe()
    df_date = facts.query().by_concept("NetIncomeLoss").as_of(date(2019, 5, 7)).to_dataframe()

    assert len(df_str) > 0
    assert df_str.equals(df_date)


@pytest.mark.parametrize("bad", ["not-a-date", "05/07/2019", "2019-13-45", "2019-Q2", ""])
def test_query_as_of_invalid_string_raises_eagerly(bad):
    query = FactQuery([], indices={})
    with pytest.raises(InvalidDateError, match="YYYY-MM-DD"):
        query.as_of(bad)


@pytest.mark.parametrize("bad", [123, None, 20190507.0])
def test_query_as_of_invalid_type_raises_eagerly(bad):
    query = FactQuery([], indices={})
    with pytest.raises(TypeError, match="as_of_date"):
        query.as_of(bad)
