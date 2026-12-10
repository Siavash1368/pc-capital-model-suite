"""Financial statement inputs workbook."""
import pandas as pd
import pytest

from pccap import inputs as I
from pccap.report import fs_inputs as F


@pytest.fixture(scope="module")
def book(tmp_path_factory):
    path = F.build_workbook(tmp_path_factory.mktemp("fs") / "fs.xlsx")
    return pd.read_excel(path, sheet_name=None, header=2)


def test_sheets_and_rows(book):
    assert list(book) == ["Summary", "Group_detail", "Swedish_entity", "Model_inputs", "Sources"]
    assert len(book["Group_detail"]) > 400 and len(book["Swedish_entity"]) > 100


def test_summary_matches_the_reference_file(book):
    s = book["Summary"].set_index("item")
    ref = I.load_yaml("reference_company.yaml")
    assert s.loc["Total shareholders' equity", "YE2025"] == ref["ye2025"]["balance_sheet"]["total_shareholders_equity"]["value"]
    assert s.loc["Net written premium", "YE2024"] == ref["ye2024"]["premiums"]["net_written_premium"]["total"]["value"]
    assert s["change"].dropna().round(6).equals((s["YE2025"] - s["YE2024"]).dropna().round(6))


def test_model_inputs_tie_to_the_model(book):
    m = book["Model_inputs"]
    inp = I.build("ye2025")
    prem = m[m["group"] == "Net written premium by book"]["2025"].sum()
    res = m[m["group"] == "Best-estimate net reserves by book"]["2025"].sum()
    assert prem == pytest.approx(sum(inp.premium_by_book.values()))
    assert res == pytest.approx(sum(inp.reserve_by_book.values()))
    assert m["basis"].notna().all()
