"""Stacked period blocks and partial % Change banners in earnings sales tables (GH #2183).

GitHub Issue: https://github.com/dgunning/edgartools/issues/2183

J&J's Q4 2024 earnings release stacks a Q4 block over a Full Year block in its
geographic and segment sales tables. Each block states its period in the label
column of a header row above bare-year columns ("Q4" / "Full Year" over "2024 | 2023"),
and centers "% Change" over the middle two of four percent-change columns
("Reported | Operational | Currency | Adjusted Operational").

Previously:
- The bare-year columns carried no period, so Q4 and Full Year sales facts were
  indistinguishable (fiscal_year and fiscal_period were None).
- "Reported" and "Adjusted Operational" sat outside the colspan of "% Change", so
  their percentage figures (e.g. 5.3% and 5.7%) became USD amount facts scaled by
  $1,000,000 ($5,300,000 and $5,700,000).

Ground truth: J&J 8-K 0000200406-25-000007 (Q4 2024), EX-99.1 committed verbatim under
tests/fixtures/html_gz/jnj/8k_2025/a2024q4exhibit9912.htm.gz:
- Worldwide sales: $22,520M (Q4 2024), $21,395M (Q4 2023), $88,821M (FY 2024), $85,159M (FY 2023)
- Segment sales: Innovative Medicine $14,332M (Q4 2024) / $56,964M (FY 2024);
  MedTech $8,188M (Q4 2024) / $31,857M (FY 2024)
- Geographic sales: U.S. $13,204M (Q4 2024) / $50,302M (FY 2024);
  International $9,316M (Q4 2024) / $38,519M (FY 2024)
- Reported (5.3%, 4.3%) and Adjusted Operational (5.7%, 5.4%) percent-change columns
  emit no amount facts.
"""
import gzip
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from edgar.earnings import EarningsRelease

pytestmark = pytest.mark.fast

FIXTURES = Path(__file__).parents[2] / "fixtures" / "html_gz"


@pytest.fixture(scope="module")
def jnj_facts():
    path = next((FIXTURES / "jnj").glob("8k_*/*.htm.gz"))
    html = gzip.decompress(path.read_bytes()).decode("utf-8")
    return EarningsRelease(SimpleNamespace(content=html, document=path.name[:-3]), "1231").to_facts_dataframe()


def _release_from_html(table_html: str, fiscal_year_end: str = "1231") -> EarningsRelease:
    return EarningsRelease(
        SimpleNamespace(content=f"<html><body>{table_html}</body></html>", document="ex99.htm"),
        fiscal_year_end,
    )


def test_jnj_worldwide_sales_have_q4_and_full_year_periods(jnj_facts):
    ww = jnj_facts[jnj_facts.label == "Worldwide"]
    assert len(ww) == 8  # 4 periods x 2 sales tables (geographic + segment)
    pairs = {
        (row.fiscal_year, row.fiscal_period, row.numeric_value, row.unit)
        for row in ww.itertuples(index=False)
    }
    assert pairs == {
        (2024, "Q4", 22_520_000_000.0, "USD"),
        (2023, "Q4", 21_395_000_000.0, "USD"),
        (2024, "FY", 88_821_000_000.0, "USD"),
        (2023, "FY", 85_159_000_000.0, "USD"),
    }


def test_jnj_geographic_and_segment_sales_periods(jnj_facts):
    def period_values(label: str):
        sub = jnj_facts[jnj_facts.label == label]
        return {(row.fiscal_year, row.fiscal_period): row.numeric_value for row in sub.itertuples(index=False)}

    assert period_values("U.S.") == {
        (2024, "Q4"): 13_204_000_000.0,
        (2023, "Q4"): 12_009_000_000.0,
        (2024, "FY"): 50_302_000_000.0,
        (2023, "FY"): 46_444_000_000.0,
    }
    assert period_values("International") == {
        (2024, "Q4"): 9_316_000_000.0,
        (2023, "Q4"): 9_386_000_000.0,
        (2024, "FY"): 38_519_000_000.0,
        (2023, "FY"): 38_715_000_000.0,
    }
    assert period_values("Innovative Medicine") == {
        (2024, "Q4"): 14_332_000_000.0,
        (2023, "Q4"): 13_722_000_000.0,
        (2024, "FY"): 56_964_000_000.0,
        (2023, "FY"): 54_759_000_000.0,
    }
    assert period_values("MedTech") == {
        (2024, "Q4"): 8_188_000_000.0,
        (2023, "Q4"): 7_673_000_000.0,
        (2024, "FY"): 31_857_000_000.0,
        (2023, "FY"): 30_400_000_000.0,
    }


def test_jnj_percent_change_columns_emit_no_amount_facts(jnj_facts):
    sales = jnj_facts[jnj_facts.label.isin(["U.S.", "International", "Worldwide", "Innovative Medicine", "MedTech"])]
    assert len(sales) == 24  # 6 rows x 2 year columns x 2 sales tables
    assert sales.fiscal_period.notna().all()
    assert sales.numeric_value.min() > 1_000_000_000.0


def test_stacked_dated_blocks_resolve_exact_dates():
    """Synthetic: stacked blocks with dated phrases above bare years."""
    html = """
    <table>
      <thead>
        <tr><td>Three Months Ended December 31,</td><td></td><td></td></tr>
        <tr><td>($ in Millions)</td><td>2024</td><td>2023</td></tr>
      </thead>
      <tbody>
        <tr><td>North America</td><td>$100</td><td>$90</td></tr>
        <tr><td>Year Ended December 31,</td><td></td><td></td></tr>
        <tr><td>($ in Millions)</td><td>2024</td><td>2023</td></tr>
        <tr><td>North America</td><td>$400</td><td>$360</td></tr>
      </tbody>
    </table>
    """
    facts = _release_from_html(html).to_facts_dataframe()
    assert len(facts) == 4
    rows = {
        (r.period_start, r.period_end, r.fiscal_year, r.fiscal_period): r.numeric_value
        for r in facts.itertuples(index=False)
    }
    assert rows == {
        (date(2024, 10, 1), date(2024, 12, 31), 2024, "Q4"): 100_000_000.0,
        (date(2023, 10, 1), date(2023, 12, 31), 2023, "Q4"): 90_000_000.0,
        (date(2024, 1, 1), date(2024, 12, 31), 2024, "FY"): 400_000_000.0,
        (date(2023, 1, 1), date(2023, 12, 31), 2023, "FY"): 360_000_000.0,
    }


def test_partial_change_banner_does_not_absorb_period_currency_or_other_groups():
    """Synthetic: a partial % Change banner must not swallow adjacent period, dollar, or sibling-group columns."""
    html = """
    <table>
      <thead>
        <tr>
          <td></td>
          <td colspan="4">Group A</td>
          <td colspan="1">Group B</td>
        </tr>
        <tr>
          <td>Q4</td>
          <td></td>
          <td></td>
          <td>% Change</td>
          <td></td>
          <td></td>
        </tr>
        <tr>
          <td>($ in Millions)</td>
          <td>2024</td>
          <td>Reported</td>
          <td>Operational</td>
          <td>Total ($)</td>
          <td>Other</td>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td>Widget</td>
          <td>$200</td>
          <td>5.0%</td>
          <td>4.0</td>
          <td>$350</td>
          <td>99</td>
        </tr>
        <tr>
          <td>Gadget</td>
          <td>$100</td>
          <td>2.0%</td>
          <td>1.5</td>
          <td>$150</td>
          <td>50</td>
        </tr>
      </tbody>
    </table>
    """
    er = _release_from_html(html)
    cols = list(er.financial_tables[0].dataframe.columns)
    assert any("Reported" in c and "% Change" in c for c in cols)
    assert any("Operational" in c and "% Change" in c for c in cols)
    assert all(not ("Total ($)" in c and "% Change" in c) for c in cols)
    assert all(not ("Other" in c and "% Change" in c) for c in cols)

    facts = er.to_facts_dataframe()
    widget_vals = set(facts[facts.label == "Widget"].numeric_value)
    assert 200_000_000.0 in widget_vals
    assert 350_000_000.0 in widget_vals
    assert 99_000_000.0 in widget_vals
    assert 5_000_000.0 not in widget_vals
    assert 4_000_000.0 not in widget_vals


def test_spanning_top_block_period_switches_for_later_blocks():
    """Synthetic: when the first block's period spans all columns, a later block still overrides it."""
    html = """
    <table>
      <thead>
        <tr><td colspan="3">Q4</td></tr>
        <tr><td>($ in Millions)</td><td>2024</td><td>2023</td></tr>
      </thead>
      <tbody>
        <tr><td>U.S.</td><td>$100</td><td>$90</td></tr>
        <tr><td colspan="3">Full Year</td></tr>
        <tr><td>($ in Millions)</td><td>2024</td><td>2023</td></tr>
        <tr><td>U.S.</td><td>$400</td><td>$360</td></tr>
      </tbody>
    </table>
    """
    facts = _release_from_html(html).to_facts_dataframe()
    got = {(r.fiscal_year, r.fiscal_period): r.numeric_value for r in facts.itertuples(index=False)}
    assert got == {
        (2024, "Q4"): 100_000_000.0,
        (2023, "Q4"): 90_000_000.0,
        (2024, "FY"): 400_000_000.0,
        (2023, "FY"): 360_000_000.0,
    }

