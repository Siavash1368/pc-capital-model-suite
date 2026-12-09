"""Board deck: structure, footer, layout bounds, and slide numbers tied to the model's values."""
import pytest
from pptx import Presentation
from pptx.util import Inches, Pt

from pccap import inputs as I
from pccap.analysis import integrated, reconcile
from pccap.report import deck


@pytest.fixture(scope="module")
def prs(tmp_path_factory):
    path = deck.build_deck(tmp_path_factory.mktemp("deck") / "capital_deck.pptx")
    assert path.exists() and path.stat().st_size > 0
    return Presentation(str(path))


def shape_text(shape) -> str:
    if shape.has_text_frame:
        return shape.text_frame.text
    if getattr(shape, "has_table", False) and shape.has_table:
        return "\n".join(c.text_frame.text for row in shape.table.rows for c in row.cells)
    return ""


def slide_text(slide) -> str:
    return "\n".join(shape_text(s) for s in slide.shapes)


def tables(slide) -> list[list[list[str]]]:
    return [[[c.text_frame.text for c in row.cells] for row in s.table.rows]
            for s in slide.shapes if getattr(s, "has_table", False) and s.has_table]


def test_slide_count_and_format(prs):
    assert 10 <= len(prs.slides) <= 12
    assert prs.slide_width / prs.slide_height == pytest.approx(16 / 9, rel=1e-3)
    assert prs.core_properties.author == "pccap"
    assert prs.core_properties.last_modified_by == "pccap"


def test_every_slide_has_title_footer_number_and_notes(prs):
    for n, slide in enumerate(prs.slides, start=1):
        title = slide.shapes.title
        assert title is not None and title.text_frame.text.strip(), f"slide {n} has no title"
        size = title.text_frame.paragraphs[0].runs[0].font.size.pt
        if n > 1:
            assert deck._lines(title.text_frame.text, deck.WIDTH, size) <= 2, f"slide {n} title runs over two lines"
        texts = [s.text_frame.text for s in slide.shapes if s.has_text_frame]
        assert deck.FOOTER in texts, f"slide {n} has no footer"
        assert str(n) in texts, f"slide {n} has no slide number"
        assert slide.notes_slide.notes_text_frame.text.strip(), f"slide {n} has no speaker notes"


def test_no_empty_placeholders_or_text_boxes(prs):
    for n, slide in enumerate(prs.slides, start=1):
        for ph in slide.placeholders:
            assert ph.has_text_frame and ph.text_frame.text.strip(), f"slide {n}: empty placeholder {ph.name}"
        for s in slide.shapes:
            if s.has_text_frame:
                assert s.text_frame.text.strip(), f"slide {n}: empty text box {s.name}"
            if getattr(s, "has_table", False) and s.has_table:
                body = [c.text_frame.text for row in list(s.table.rows)[1:] for c in row.cells]
                assert all(t.strip() for t in body), f"slide {n}: empty table cell"


def test_shapes_stay_inside_the_slide_and_above_the_footer(prs):
    footer_top = Inches(7.0)
    for n, slide in enumerate(prs.slides, start=1):
        for s in slide.shapes:
            height = s.height
            if getattr(s, "has_table", False) and s.has_table:
                height = max(height, sum(r.height for r in s.table.rows))
                assert sum(c.width for c in s.table.columns) <= s.width + Inches(0.01)
            assert s.left >= 0 and s.top >= 0, f"slide {n}: {s.name} starts outside the slide"
            assert s.left + s.width <= prs.slide_width + Inches(0.01), f"slide {n}: {s.name} runs off the right edge"
            assert s.top + height <= prs.slide_height, f"slide {n}: {s.name} runs off the bottom edge"
            is_footer = s.has_text_frame and (s.text_frame.text == deck.FOOTER or s.text_frame.text == str(n))
            if not is_footer:
                assert s.top + height <= footer_top, f"slide {n}: {s.name} runs into the footer"


def test_font_sizes_and_chart_resolution(prs):
    for n, slide in enumerate(prs.slides, start=1):
        for s in slide.shapes:
            if s.has_text_frame and s.text_frame.text not in (deck.FOOTER, str(n)):
                sizes = [r.font.size for p in s.text_frame.paragraphs for r in p.runs]
                assert sizes and min(sizes) >= Pt(12), f"slide {n}: body text below 12 pt in {s.name}"
            if getattr(s, "has_table", False) and s.has_table:
                sizes = [r.font.size for row in s.table.rows for c in row.cells for p in c.text_frame.paragraphs
                         for r in p.runs]
                assert min(sizes) >= Pt(10), f"slide {n}: table text below 10 pt"
            if s.shape_type is not None and hasattr(s, "image"):
                assert s.image.size[0] / (s.width / 914400) >= 200, f"slide {n}: chart below 200 dpi"


def test_slide_2_matches_the_framework_evaluation(prs):
    ev = integrated.evaluate(I.build("ye2025"))
    table = tables(prs.slides[1])[0]
    assert table[0][:4] == ["Framework", "Scope", "Required", "Available"]
    rows = {r[0].replace(" (binding)", ""): r for r in table[1:]}
    assert list(rows) == list(ev["framework"])
    for r in ev.itertuples():
        cells = rows[r.framework]
        assert cells[1] == r.scope
        assert cells[2] == deck.fmt_m(r.required)
        assert cells[3] == deck.fmt_m(r.available)
        assert cells[4].split("\n")[0] == deck.fmt_metric(r.metric, r.metric_definition)
        assert cells[6] == deck.fmt_m(r.headroom)
        assert cells[7] == deck.fmt_pct(r.headroom_pct_of_available)
        assert f"{r.unverified_parameters_used} unverified" in cells[8]
        assert (" (binding)" in table[1:][r.Index][0]) == bool(r.binding)
    binding = ev[ev["binding"]].iloc[0]["framework"]
    assert f"({binding})" in prs.slides[1].shapes.title.text_frame.text
    assert f"Binding constraint: {binding}" in slide_text(prs.slides[1])


def test_slide_10_matches_the_reconciliation(prs):
    rec = reconcile.run()
    slide = prs.slides[9]
    table = next(t for t in tables(slide) if t[0][:3] == ["Year-end", "Model ECR", "Disclosed ECR"])
    assert len(table) == len(rec) + 1
    for cells, r in zip(table[1:], rec.itertuples()):
        assert cells == [r.year_end, deck.fmt_m(r.model_ecr), deck.fmt_m(r.disclosed_ecr), deck.fmt_chg(r.ecr_gap),
                         f"{r.ecr_gap_pct * 100:+.1f}%", deck.fmt_pct(r.model_ratio), deck.fmt_pct(r.disclosed_ratio)]
    title = slide.shapes.title.text_frame.text
    assert deck.fmt_pct(rec["ecr_gap_pct"].abs().min()) in title and deck.fmt_pct(rec["ecr_gap_pct"].abs().max()) in title
    assert "unexplained" in title


def test_company_statement_is_shown_as_a_comparison_only(prs):
    text = slide_text(prs.slides[7])
    assert deck.COMPANY_LPT_STATEMENT in text and "for comparison only" in text
    others = "\n".join(slide_text(s) for k, s in enumerate(prs.slides) if k != 7)
    assert deck.COMPANY_LPT_STATEMENT not in others
