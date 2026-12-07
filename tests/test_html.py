"""The HTML report: structure, tabs, charts, escaping, theme, no external assets."""

import re
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path

import pytest
from helpers import POLICY, row, rows, run
from test_demo import AN, COUNTS

from hcahps_lab.html_report import MONTHS, TABS, hbar_svg, heat_svg, pchart_svg, stack_svg, to_html
from hcahps_lab.reports import NOTE

ROOT = Path(__file__).resolve().parents[1]
HTML = to_html(AN)
TAB_IDS = [k for k, _ in TABS]


class Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.tags, self.errors, self.ids = [], [], [], []
        self.void = {"meta", "br", "line", "rect", "circle", "polyline", "path", "input", "link",
                     "img", "hr"}

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.ids += [v for k, v in attrs if k == "id"]
        if tag not in self.void:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.tags.append(tag)

    def handle_endtag(self, tag):
        if tag in self.void:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append((tag, list(self.stack[-3:])))
        else:
            self.stack.pop()


P = Collect()
P.feed(HTML)


def test_document_shell():
    assert HTML.startswith("<!doctype html>") and HTML.rstrip().endswith("</html>")
    assert '<html lang="en">' in HTML and "<title>hcahps-lab report</title>" in HTML
    assert 'name="viewport"' in HTML


def test_tags_are_balanced():
    assert P.errors == [] and P.stack == []


def test_ids_are_unique():
    assert len(P.ids) == len(set(P.ids))


@pytest.mark.parametrize("tab", TAB_IDS)
def test_every_tab_has_a_section_and_a_nav_link(tab):
    assert f'<section id="{tab}"' in HTML and f'<a href="#{tab}">' in HTML


def test_only_overview_is_visible_at_first():
    assert '<section id="overview">' in HTML
    assert sum(f'<section id="{t}" hidden>' in HTML for t in TAB_IDS) == len(TAB_IDS) - 1


def test_tab_order_and_labels():
    assert TAB_IDS == ["overview", "scores", "groups", "units", "trends", "drivers", "comments",
                       "quality"]
    assert [v for _, v in TABS][0] == "Overview"


def test_no_external_assets():
    assert not re.search(r"(src|href)=\"https?://", HTML)
    assert "<script src" not in HTML and "@import" not in HTML and "url(http" not in HTML


def test_no_inline_event_handlers_or_remote_fetch():
    assert not re.search(r"\son(click|load|error)=", HTML)
    assert "fetch(" not in HTML and "XMLHttpRequest" not in HTML


def test_theme_support():
    assert "prefers-color-scheme:dark" in HTML and 'data-theme' in HTML
    assert 'id="theme"' in HTML and "backdrop-filter:blur" in HTML


def test_frosted_glass_look():
    assert "radial-gradient" in HTML and "border-radius:999px" in HTML


def test_hash_navigation_script_lists_every_tab():
    for t in TAB_IDS:
        assert f"'{t}'" in HTML


def test_svg_charts_are_present_and_labelled():
    svgs = re.findall(r"<svg [^>]*>", HTML)
    assert len(svgs) > 40 and all("aria-label" in s for s in svgs)


def test_one_chart_box_per_scope_and_composite_plus_the_story():
    assert HTML.count('<div class="chartbox">') == 8 * 7 + 1


def test_story_is_stated_in_the_overview():
    ov = HTML.split('<section id="scores"')[0]
    assert "ORTHO Room and quiet top-box fell from 50.8% (n=130) to 33.0% (n=264)" in ov
    assert "Noise at night comments rose" in ov


def test_trends_default_to_the_story_unit():
    assert 'class="on" data-s="ORTHO"' in HTML and 'class="on" data-s="ALL"' not in HTML
    assert '<div class="spanel" data-s="ORTHO">' in HTML
    assert '<div class="spanel" data-s="ALL" hidden>' in HTML


def test_tiles_show_headline_rates():
    assert "64.8%" in HTML and "65.5%" in HTML and "29.7%" in HTML and "2,328" in HTML


def test_exploratory_label_on_the_units_tab():
    units = HTML.split('<section id="units"')[1].split("<section")[0]
    assert "Exploratory" in units and "Benjamini-Hochberg" in units


def test_units_tab_lists_every_tested_comparison():
    units = HTML.split('<section id="units"')[1].split("<section")[0]
    assert units.count("<tr>") >= 55


def test_suppressed_cells_say_so():
    groups = HTML.split('<section id="groups"')[1].split("<section")[0]
    assert "n=24, suppressed" in groups


def test_drivers_note_says_association_not_cause():
    assert "Association, not cause" in HTML


def test_small_n_note_names_the_policy_minimum():
    assert "under n=30" in HTML


def test_footer_carries_the_scope_note():
    assert NOTE in HTML.replace("&amp;", "&")
    for s in ("not the official survey", "not star ratings", "no vendor percentile"):
        assert s in HTML


def test_quality_tab_lists_every_rule_with_counts():
    q = HTML.split('<section id="quality"')[1]
    for rule, n in COUNTS.items():
        assert f'<td class="">{rule}</td>' in q and f'<td class="n">{n}</td>' in q


def test_findings_table_has_one_row_per_issue():
    assert len(re.findall(r'<tr data-rule="HC\d{3}">', HTML)) == 79


def test_filter_buttons_only_for_rules_that_fired():
    assert HTML.count('data-k="HC0') == len([c for c in COUNTS.values() if c])


def test_response_panel_present_with_sent_file():
    assert "Response rate by unit" in HTML and "n/a, HC011" in HTML


def test_response_panel_absent_without_sent_file(tmp_path):
    assert "Response rate by unit" not in to_html(run(tmp_path, rows(3)))


def test_personal_info_never_reaches_the_report(tmp_path):
    data = [row(comment="food was cold. Call me at 555-0142 or pat.sample@example.org")]
    out = to_html(run(tmp_path, data))
    assert "555-0142" not in out and "pat.sample" not in out and "[redacted]" in out


def test_html_in_comments_is_escaped(tmp_path):
    data = [row(survey_id=str(i), comment="food <script>alert(1)</script> & more")
            for i in range(3)]
    out = to_html(run(tmp_path, data))
    assert "<script>alert(1)" not in out and "&lt;script&gt;alert(1)" in out


def test_html_in_unit_names_is_escaped(tmp_path):
    out = to_html(run(tmp_path, [row(unit="<b>x</b>")]))
    assert "<b>x</b>" not in out and "&lt;b&gt;x&lt;/b&gt;" in out


def test_report_is_deterministic():
    assert to_html(AN) == HTML


def test_report_size_is_reasonable():
    assert 100_000 < len(HTML.encode("utf-8")) < 600_000


def test_report_has_no_carriage_returns_or_em_dashes():
    assert "\r" not in HTML and chr(0x2014) not in HTML


def test_empty_dataset_still_renders(tmp_path):
    out = to_html(run(tmp_path, []))
    assert "<!doctype html>" in out and "Returns analysed" in out


def test_no_story_message_on_flat_data(tmp_path):
    assert "No unit stands out" in to_html(run(tmp_path, rows(40)))


def test_stack_svg_suppressed_row():
    svg = stack_svg([("X", {"n": 4, "suppressed": True})])
    assert "suppressed, n=4" in svg


def test_stack_svg_bar_widths_sum_to_the_track():
    c = {"n": 100, "suppressed": False, "top": 50.0, "middle": 30.0, "bottom": 20.0}
    widths = [float(w) for w in re.findall(r'class="(?:tb|mb|bb)"[^>]* width="([\d.]+)"',
                                           stack_svg([("X", c)]))]
    assert len(widths) == 3 and sum(widths) == pytest.approx(640 - 190 - 70, abs=0.2)


def test_hbar_svg_scales_to_max():
    svg = hbar_svg([("a", 50.0, ""), ("b", 100.0, "")], "t", 100, 100)
    assert 'width="225.0"' in svg or 'width="225"' in svg


def test_pchart_svg_without_enough_data():
    ch = {"center": None, "points": [{"month": "2026-01", "n": 3, "p": None, "suppressed": True,
                                      "ucl": None, "lcl": None, "signal": ""}], "runs": []}
    assert "Too few months" in pchart_svg(ch, "X")


def test_pchart_svg_marks_signal_points():
    ch = AN.trends["ORTHO"]["environment"]
    svg = pchart_svg(ch, "ORTHO")
    assert svg.count('class="dot run"') + svg.count('class="dot late"') >= 6
    assert "Signal: 6 months below the center line" in svg


def test_pchart_names_limit_months_in_text_not_only_colour():
    pts = [{"month": f"2026-0{m}", "n": 100, "p": 50.0, "suppressed": False, "ucl": 60.0,
            "lcl": 40.0, "signal": ""} for m in range(1, 5)]
    pts[2].update(p=70.0, signal="limit")
    svg = pchart_svg({"center": 50.0, "points": pts, "runs": []}, "x")
    assert 'class="dot late"' in svg and "Beyond a limit: Mar." in svg


def test_table_headers_have_column_scope():
    heads = re.findall(r"<th[ >][^>]*", HTML)
    assert heads and all('scope="col"' in h for h in heads)


def test_pchart_month_labels():
    svg = pchart_svg(AN.trends["ALL"]["nurse_communication"], "x")
    for m in MONTHS[:9]:
        assert f">{m}<" in svg


def test_heat_svg_has_a_cell_per_unit_and_measure():
    svg = heat_svg(AN)
    assert svg.count("<title>") == 54 and svg.count(">n/a<") == 9


def test_heat_svg_outlines_flagged_cells():
    assert heat_svg(AN).count('stroke="var(--ink)"') == sum(c["flag"] for c in AN.comparisons)


def test_a_wider_policy_changes_the_note(tmp_path):
    out = to_html(run(tmp_path, rows(3), replace(POLICY, min_n=7)))
    assert "under n=7" in out


@pytest.mark.parametrize("tab", TAB_IDS)
def test_every_tab_opens_with_a_takeaway(tab):
    section = HTML.split(f'<section id="{tab}"')[1].split("<section")[0]
    assert section.count('<p class="take">') == 1


def test_pchart_breaks_the_line_at_suppressed_months():
    ch = AN.trends["ORTHO"]["pain_management"]
    gaps = sum(p["p"] is None for p in ch["points"])
    svg = pchart_svg(ch, "x")
    assert gaps and svg.count('class="gap"') == gaps and 'class="dot sup"' not in svg
    for line in re.findall(r'<polyline class="ln l0" points="([^"]+)"', svg):
        assert len(line.split()) >= 2
    assert svg.count('class="ln l0"') < len(ch["points"]) - gaps
    assert "Not plotted, too few returns" in svg


def test_pchart_without_gaps_is_one_line():
    svg = pchart_svg(AN.trends["ALL"]["nurse_communication"], "x")
    assert svg.count('class="ln l0"') == 1 and 'class="gap"' not in svg


def test_tiny_q_values_print_as_a_bound():
    units = HTML.split('<section id="units"')[1].split("<section")[0]
    assert "&lt;0.0001" in units and ">0.0000<" not in units


def test_service_line_names_are_escaped(tmp_path):
    out = to_html(run(tmp_path, [row(survey_id=str(i), service_line="<i>x</i>")
                                 for i in range(3)]))
    assert "<i>x</i>" not in out and "&lt;i&gt;x&lt;/i&gt;" in out
