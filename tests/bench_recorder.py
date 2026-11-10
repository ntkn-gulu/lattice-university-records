"""Records what every test really did and writes the test report.

While a test runs we keep its "trail":
  - each HTTP request it sent to the app (method, path, status, event / error code),
  - each audit-log row it caused (read back from the test database),
  - short notes the test adds with observe() (measured values, DB errors).
Login steps done only to prepare a test run inside quiet() and are left out.

After a full run (`pytest` with no filters) the trails are joined with the
catalogue (tests/catalogue.py) and written to:
  evidence/test-results.json   machine-readable, every check and every case
  evidence/test-results.md     8-field table for the report appendix
  evidence/test-bench.html     Test Bench page that replays the real results
"""
import datetime
import json
import os
import platform
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote_plus

import pytest
from flask import request, request_finished

from catalogue import CASES, GROUPS

REPO_ROOT    = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = REPO_ROOT / "evidence"
TEMPLATE     = REPO_ROOT / "tools" / "bench" / "test_bench_template.html"
DATA_MARKER  = "__BENCH_DATA__"
MAX_LINES    = 8                                           # trail lines kept per check in the report

_db = {"max_id": None, "rows_after": None, "server_version": None}   # set by conftest.configure_database()
_current = None                                            # trail of the running test
_quiet_depth = 0
_records = {}                                              # nodeid -> record
_started_at = time.time()


# ---------- wiring from conftest ----------

def configure_database(max_id, rows_after, server_version):
    """conftest gives us three small read-only DB helpers (superuser, lattice_test)."""
    _db.update(max_id=max_id, rows_after=rows_after, server_version=server_version)


def _record(nodeid: str) -> dict:
    return _records.setdefault(nodeid, {"nodeid": nodeid, "outcome": "not run", "duration": 0.0,
                                        "http": [], "audit": [], "notes": []})


def begin(item):
    global _current
    record = _record(item.nodeid)
    record["function"] = item.originalname or item.name
    record["file"] = item.nodeid.split("::")[0]
    _current = {"record": record, "audit_from": _db["max_id"](), "skip": []}


def end():
    global _current
    if _current is None:
        return
    rows = _db["rows_after"](_current["audit_from"])
    skip = _current["skip"]
    _current["record"]["audit"] = [
        row for row in rows if not any(low < row["id"] <= high for low, high in skip)]
    _current = None


def observe(text: str):
    """Add a short, human-readable fact to the running test's actual result."""
    if _current is not None:
        _current["record"]["notes"].append(str(text))


@contextmanager
def quiet():
    """Requests and audit rows inside this block are setup, not part of the test."""
    global _quiet_depth
    low = _db["max_id"]() if _current is not None and _quiet_depth == 0 else None
    _quiet_depth += 1
    try:
        yield
    finally:
        _quiet_depth -= 1
        if low is not None:
            _current["skip"].append((low, _db["max_id"]()))


def _on_request_finished(sender, response, **extra):
    if _current is None or _quiet_depth:
        return
    code = None
    if response.is_json:
        body = response.get_json(silent=True) or {}
        code = body.get("event") or body.get("error")
    _current["record"]["http"].append({
        "method": request.method,
        "path": unquote_plus(request.full_path.rstrip("?")),
        "status": response.status_code,
        "code": code,
    })


request_finished.connect(_on_request_finished)            # fires for every Flask app in the run


# ---------- pytest hooks (imported into conftest) ----------

@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    record = _record(item.nodeid)
    record.setdefault("function", item.originalname or item.name)
    record.setdefault("file", item.nodeid.split("::")[0])
    if report.when == "call" or (report.when == "setup" and not report.passed):
        record["outcome"] = report.outcome
        record["duration"] = round(report.duration, 4)
        if report.failed:
            lines = [line for line in report.longreprtext.splitlines() if line.strip()]
            record["error"] = lines[-1][:300] if lines else "failed"
    elif report.when == "teardown" and report.failed:
        record["outcome"] = "failed"
        record["error"] = "teardown failed"
    return report


def _is_full_run(config) -> bool:
    if os.environ.get("LATTICE_NO_BENCH") == "1":
        return False
    option = config.option
    if getattr(option, "keyword", "") or getattr(option, "markexpr", ""):
        return False
    if getattr(option, "lf", False) or getattr(option, "failedfirst", False):
        return False
    return config.args_source == pytest.Config.ArgsSource.TESTPATHS


def pytest_sessionfinish(session, exitstatus):
    if not _records or not _is_full_run(session.config):
        return
    data = build_results()
    EVIDENCE_DIR.mkdir(exist_ok=True)
    (EVIDENCE_DIR / "test-results.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    (EVIDENCE_DIR / "test-results.md").write_text(build_markdown(data), encoding="utf-8")
    if TEMPLATE.is_file():
        (EVIDENCE_DIR / "test-bench.html").write_text(build_html(data), encoding="utf-8")
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter:
        totals = data["totals"]
        reporter.write_line(
            f"Test Bench: {totals['cases_passed']}/{totals['cases']} cases, "
            f"{totals['passed']}/{totals['checks']} checks passed -> evidence/test-bench.html")


# ---------- building the report ----------

def _audit_line(row: dict) -> str:
    actor = row.get("actor_username") or "anonymous"
    return f"audit #{row['id']} {row['event_type']} · {row['result']} · {actor} · {row.get('target') or '-'}"


def _http_lines(calls: list[dict]) -> list[str]:
    """'POST /grades/7 → 403 grade_write_denied', with repeats folded into ×N."""
    counted: dict[str, int] = {}
    for call in calls:
        line = f"{call['method']} {call['path']} → {call['status']}"
        if call.get("code"):
            line += f" {call['code']}"
        counted[line] = counted.get(line, 0) + 1
    return [line if n == 1 else f"{line} ×{n}" for line, n in counted.items()]


def _git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _case_actual(checks: list[dict]) -> list[str]:
    lines: list[str] = []
    for check in checks:
        for note in check["notes"]:
            if note not in lines:
                lines.append(note)
    http = _http_lines([call for check in checks for call in check["http"]])
    lines += [f"HTTP {line}" for line in http[:MAX_LINES]]
    if len(http) > MAX_LINES:
        lines.append(f"… {len(http) - MAX_LINES} more requests in test-results.json")
    for check in checks:
        if check["outcome"] == "failed":
            lines.append(f"FAILED {check['function']}: {check.get('error', '')}")
    return lines


def build_results() -> dict:
    records = sorted(_records.values(), key=lambda r: r["nodeid"])
    by_function: dict[str, list[dict]] = {}
    for record in records:
        by_function.setdefault(record.get("function", ""), []).append(record)

    case_of: dict[str, str] = {}
    cases = []
    for case in CASES:
        checks = [r for name in case["tests"] for r in by_function.get(name, [])]
        for name in case["tests"]:
            case_of.setdefault(name, case["id"])
        ran = [c for c in checks if c["outcome"] != "not run"]
        if not ran or len(ran) < len(checks):
            result = "NOT RUN"
        elif all(c["outcome"] == "passed" for c in ran):
            result = "PASS"
        else:
            result = "FAIL"
        audit_rows = [row for c in checks for row in c["audit"]]
        cases.append({
            "id": case["id"],
            "mandatory": int(case["id"][1:]) <= 20,
            "group": case["group"],
            "group_title": GROUPS[case["group"]],
            "title": case["title"],
            "precondition": case["precondition"],
            "role": case["role"],
            "request": case["request"],
            "expected": case["expected"],
            "actual": _case_actual(checks),
            "result": result,
            "evidence": {
                "checks": [{"nodeid": c["nodeid"], "outcome": c["outcome"], "duration": c["duration"]}
                           for c in checks],
                "audit": [_audit_line(row) for row in audit_rows],
                "duration": round(sum(c["duration"] for c in checks), 3),
            },
        })

    check_list = []
    for record in records:
        check_list.append({
            "nodeid": record["nodeid"], "file": record.get("file"), "function": record.get("function"),
            "outcome": record["outcome"], "duration": record["duration"],
            "case": case_of.get(record.get("function", "")),
            "notes": record["notes"], "http": _http_lines(record["http"]),
            "audit": [_audit_line(row) for row in record["audit"]],
            **({"error": record["error"]} if "error" in record else {}),
        })

    passed = sum(1 for r in records if r["outcome"] == "passed")
    return {
        "system": "Lattice — University Records",
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "duration_s": round(time.time() - _started_at, 2),
        "environment": {
            "python": platform.python_version(),
            "pytest": pytest.__version__,
            "postgresql": _db["server_version"]() if _db["server_version"] else None,
            "os": f"{platform.system()} {platform.release()}",
            "git_commit": _git_commit(),
            "database": "lattice_test (separate from the demo database)",
        },
        "totals": {
            "checks": len(records),
            "passed": passed,
            "failed": sum(1 for r in records if r["outcome"] == "failed"),
            "skipped": sum(1 for r in records if r["outcome"] == "skipped"),
            "cases": len(cases),
            "cases_passed": sum(1 for c in cases if c["result"] == "PASS"),
            "mandatory_passed": sum(1 for c in cases if c["mandatory"] and c["result"] == "PASS"),
            "own_passed": sum(1 for c in cases if not c["mandatory"] and c["result"] == "PASS"),
        },
        "groups": GROUPS,
        "cases": cases,
        "checks": check_list,
    }


def _cell(text) -> str:
    """One Markdown table cell: escaped so that test text such as <script> stays plain text."""
    items = text if isinstance(text, list) else [text]
    escaped = [str(item).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
               .replace("|", "\\|").replace("\n", " ") for item in items]
    return "<br>".join(escaped)


def build_markdown(data: dict) -> str:
    totals = data["totals"]
    env = data["environment"]
    out = [
        "# Lattice — security test results",
        "",
        f"Generated by `pytest` on {data['generated_at']} "
        f"(Python {env['python']}, pytest {env['pytest']}, PostgreSQL {env['postgresql']}, "
        f"commit {env['git_commit'] or 'none'}).",
        "",
        f"**{totals['cases_passed']} / {totals['cases']} test cases passed** "
        f"(mandatory T01–T20: {totals['mandatory_passed']} / 20, own T21–T35: {totals['own_passed']} / 15). "
        f"Automated checks: {totals['passed']} / {totals['checks']} passed in {data['duration_s']} s.",
        "",
        "Every case below is filled in from the real run: *Actual result* lists what the test observed, "
        "the HTTP requests it sent and their status codes; *Evidence* lists the pytest checks and the "
        "audit-log rows the case created.",
        "",
        "| ID | Precondition | Role | Request / action | Expected result | Actual result | Pass/Fail | Evidence |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for case in data["cases"]:
        evidence = [c["nodeid"] for c in case["evidence"]["checks"]]
        audit = case["evidence"]["audit"]
        if audit:
            evidence += audit[:4] + ([f"… {len(audit) - 4} more audit rows"] if len(audit) > 4 else [])
        out.append("| " + " | ".join([
            f"**{case['id']}** {_cell(case['title'])}", _cell(case["precondition"]), _cell(case["role"]),
            _cell(case["request"]), _cell(case["expected"]), _cell(case["actual"]),
            f"**{case['result']}**", _cell([f"`{e}`" if "::" in e else e for e in evidence]),
        ]) + " |")
    out += ["", "## All automated checks", "", "| Check | Case | Result | Time (s) |", "|---|---|---|---|"]
    for check in data["checks"]:
        out.append(f"| `{check['nodeid']}` | {check['case'] or '—'} | {check['outcome']} | {check['duration']} |")
    return "\n".join(out) + "\n"


def build_html(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    payload = payload.replace("</", "<\\/").replace("<!--", "<\\!--")   # cannot close the script tag
    return TEMPLATE.read_text(encoding="utf-8").replace(DATA_MARKER, payload)


if __name__ == "__main__":
    # Rebuild the Markdown and HTML report from the stored JSON (after editing the template),
    # without running the tests again:  python tests/bench_recorder.py
    stored = json.loads((EVIDENCE_DIR / "test-results.json").read_text(encoding="utf-8"))
    (EVIDENCE_DIR / "test-results.md").write_text(build_markdown(stored), encoding="utf-8")
    (EVIDENCE_DIR / "test-bench.html").write_text(build_html(stored), encoding="utf-8")
    print("rebuilt evidence/test-results.md and evidence/test-bench.html")
