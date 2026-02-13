"""Comprehensive tests for UpgradeMap core engine."""
import os
import tempfile
import pytest
from upgrademap import (
    extract_api, diff_api, scan_source, scan_directory,
    analyze_impact, format_report, BreakingChange, Usage, Impact, ImpactReport,
)

# ── extract_api ──────────────────────────────────────────────

def test_extract_api_functions_and_params():
    api = extract_api("def connect(host, port, timeout): ...\n")
    assert "connect" in api
    assert api["connect"].kind == "function"
    assert api["connect"].params == ["host", "port", "timeout"]


def test_extract_api_class_and_methods():
    src = "class Router:\n    def add_route(self, path, view): ...\n"
    api = extract_api(src)
    assert "Router" in api and api["Router"].kind == "class"
    assert "Router.add_route" in api
    assert api["Router.add_route"].params == ["path", "view"]


def test_extract_api_ignores_private():
    api = extract_api("def _helper(): ...\nclass _Internal: ...\n")
    assert len(api) == 0


# ── diff_api ─────────────────────────────────────────────────

def test_diff_symbol_removed():
    old = extract_api("def query(sql): ...\ndef connect(h): ...\n")
    new = extract_api("def connect(h): ...\n")
    changes = diff_api(old, new)
    assert len(changes) == 1
    assert changes[0].symbol == "query" and changes[0].change_type == "removed"


def test_diff_param_removed():
    old = extract_api("def connect(host, port, timeout): ...\n")
    new = extract_api("def connect(host, port): ...\n")
    changes = diff_api(old, new)
    assert len(changes) == 1
    assert changes[0].change_type == "param_removed"
    assert "timeout" in changes[0].detail


def test_diff_signature_reordered():
    old = extract_api("def render(template, context): ...\n")
    new = extract_api("def render(context, template): ...\n")
    changes = diff_api(old, new)
    assert len(changes) == 1 and changes[0].change_type == "signature_changed"


def test_diff_no_breaking_changes():
    src = "def connect(host): ...\n"
    assert diff_api(extract_api(src), extract_api(src)) == []


# ── scan_source ──────────────────────────────────────────────

def test_scan_from_import_call():
    code = "from mylib import connect\nresult = connect('localhost')\n"
    usages = scan_source(code, "app.py", "mylib")
    assert len(usages) == 1
    assert usages[0].symbol == "connect" and usages[0].line == 2


def test_scan_attribute_call():
    code = "from mylib import db\ndb.query('SELECT 1')\n"
    usages = scan_source(code, "app.py", "mylib")
    assert any(u.symbol == "db.query" for u in usages)


def test_scan_aliased_import():
    code = "from mylib import connect as cn\ncn('host')\n"
    usages = scan_source(code, "app.py", "mylib")
    assert len(usages) == 1 and usages[0].symbol == "connect"


def test_scan_ignores_other_packages():
    code = "from otherlib import connect\nconnect()\n"
    assert scan_source(code, "app.py", "mylib") == []


def test_scan_non_call_reference():
    code = "from mylib import Handler\nroutes = [Handler]\n"
    usages = scan_source(code, "app.py", "mylib")
    assert len(usages) == 1 and usages[0].symbol == "Handler"


# ── analyze_impact ───────────────────────────────────────────

def test_analyze_matches_correctly():
    changes = [BreakingChange("query", "removed", "'query' removed")]
    usages = [Usage("a.py", 10, "query"), Usage("a.py", 20, "connect")]
    report = analyze_impact(changes, usages)
    assert report.total_usages == 2 and report.affected_count == 1
    assert report.affected_files == ["a.py"]


def test_analyze_no_impact():
    changes = [BreakingChange("query", "removed", "removed")]
    usages = [Usage("a.py", 5, "connect")]
    report = analyze_impact(changes, usages)
    assert report.affected_count == 0 and report.affected_files == []


def test_analyze_method_via_class_reference():
    changes = [BreakingChange("Router.add_route", "removed", "removed")]
    usages = [Usage("a.py", 3, "Router.add_route")]
    report = analyze_impact(changes, usages)
    assert report.affected_count == 1


# ── format_report ────────────────────────────────────────────

def test_format_report_shows_impacts():
    report = ImpactReport(5, 1, ["a.py"], [
        Impact(Usage("a.py", 3, "query"),
               BreakingChange("query", "removed", "'query' removed"))])
    text = format_report(report)
    assert "Total usages:    5" in text
    assert "a.py:3" in text and "query" in text


def test_format_report_clean_when_no_impacts():
    report = ImpactReport(10, 0, [], [])
    assert "No breaking changes" in format_report(report)


# ── integration ──────────────────────────────────────────────

def test_full_pipeline_with_directory():
    with tempfile.TemporaryDirectory() as proj:
        with open(os.path.join(proj, "app.py"), "w") as f:
            f.write("from mylib import connect, query\n")
            f.write("connect('localhost')\n")
            f.write("query('SELECT 1')\n")
        old_src = "def connect(host, timeout): ...\ndef query(sql): ...\n"
        new_src = "def connect(host): ...\n"
        changes = diff_api(extract_api(old_src), extract_api(new_src))
        assert len(changes) == 2  # query removed + timeout param removed
        usages = scan_directory(proj, "mylib")
        assert len(usages) == 2  # connect() and query()
        report = analyze_impact(changes, usages)
        assert report.affected_count == 2
        assert len(report.affected_files) == 1
        text = format_report(report)
        assert "Affected usages: 2" in text


@pytest.mark.parametrize("source", ["", "x = 1\n", "import os\nos.getcwd()\n"])
def test_scan_empty_and_unrelated(source):
    assert scan_source(source, "t.py", "mylib") == []
