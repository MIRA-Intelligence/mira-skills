#!/usr/bin/env python3
"""Bridge Mira's schema-checked submit_result deliveries to Paper2MCP artifacts."""

import argparse
import json
import os
from pathlib import Path
import tempfile

import verify_workflow as workflow
from verify_mcp_server import validate_cases
from verify_workflow import read_json, require

SCANNER = "reports/tutorial-scanner.json"
FILTERED = "reports/tutorial-scanner-include-in-tools.json"
MANIFEST = ".pipeline/verification-tasks.json"
EVENTS = "reports/host-subagent-events.jsonl"
MERGED = "reports/mcp-acceptance-cases.json"


def artifact(root, name):
    path = workflow.resolve(root, name)
    require(path == root / name, f"Symlink in handoff path: {name}")
    require(not path.exists() or path.is_file(), f"Not a regular file: {name}")
    return path


def publish(path, value):
    """Publish complete bytes atomically, without replacing a concurrent write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Windows cannot link a still-open delete-on-close temporary file.
    handle = tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False)
    try:
        with handle:
            json.dump(value, handle, indent=2, allow_nan=False)
            handle.write("\n")
        os.link(handle.name, path)
    finally:
        Path(handle.name).unlink(missing_ok=True)


def check_equal(actual, expected, name):
    # Unlike Python equality, JSON distinguishes true from 1 in test assertions.
    require(json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True),
            f"{name} differs from handoff; archive stale outputs before retrying")


def derived(root, outputs, *, check_only=False):
    """Preflight the whole batch. Never replace an existing specialist artifact."""
    pending = {}
    for name, value in outputs.items():
        path = artifact(root, name)
        if check_only or path.exists():
            check_equal(read_json(path), value, name)
        else:
            pending[path] = value
    for path, value in pending.items():
        publish(path, value)


def selection(report):
    meta = report["scan_metadata"]
    require(meta["success"] is True, "Scanner reported failure")
    tutorials = report["tutorials"]
    included = [item for item in tutorials if item["include_in_tools"] is True]
    require(included, "Scanner selected no sources")
    require((meta["evaluated_count"], meta["included_count"]) == (len(tutorials), len(included)),
            "Scanner source counts disagree with tutorials")
    for item in tutorials:
        workflow.relative(item["path"])
    tools = [tool["tool_name"] for item in included for tool in item["suggested_tools"]]
    exposed = [item["tool_name"] for item in report["tool_review"] if item["decision"] == "expose"]
    workflow.names(tools, "Selected tools")
    require(sorted(tools) == sorted(exposed), "Selected tools disagree with tool_review ownership")
    return {"scan_metadata": meta, "tutorials": included}


def current_runs(root, phase):
    state = read_json(artifact(root, "reports/agent-runs.json"))
    result = workflow.validate(root, state, phase)
    require(result["success"], "; ".join(result["errors"]))
    by_id = {run["id"]: run for run in state["runs"]}
    current = {(a["role"], a["task"]): by_id[a["run_id"]] for a in result["passed_assignments"]}
    tasks = [{"module": module, "implementation_run_id": current["implementer", module]["id"]}
             for module in result["active_modules"]]
    require(tasks, "No active modules to verify")
    return current, tasks


def host_events(root):
    # The host appends terminal events, including unsuccessful retries.
    latest = {}
    with artifact(root, EVENTS).open(encoding="utf-8") as stream:
        for line in stream:
            event = json.loads(line)
            latest[event.get("assignment")] = event
    return latest


def submitted(root, events, assignment, run, name):
    # The workflow may pin a byte-identical per-attempt archive instead.
    path = artifact(root, name)
    sha = run["report_sha256"]
    workflow.check_file(root, name, sha)
    event = events.get(assignment, {})
    delivery = event.get("delivery") or {}
    require(event.get("agent_id") == run["agent_id"] and event.get("status") == "succeeded"
            and delivery.get("path") in (name, str(path)) and delivery.get("sha256") == sha
            and type(delivery.get("bytes")) is int and delivery["bytes"] == path.stat().st_size,
            f"{assignment}: missing or inconsistent host delivery in {EVENTS}")
    return read_json(path)


def verify_reports(root, current, tasks, *, complete):
    events = host_events(root)
    scanner = submitted(root, events, "scanner", current["scanner", "project"], SCANNER)
    derived(root, {FILTERED: selection(scanner), MANIFEST: tasks}, check_only=True)
    outputs = {}
    merged = {}
    for task in tasks:
        module = task["module"]
        run = current["verifier", module]
        report = submitted(root, events, f"verifier:{module}", run, f"reports/verification-{module}.json")
        require(report["success"] is True, f"{module}: verifier reported failure")
        require(report["module"] == module and report["implementation_run_id"] == task["implementation_run_id"],
                f"{module}: verifier assignment or implementation_run_id mismatch")
        require(report["tested_files"] == run["tested_files"], f"{module}: tested_files mismatch")
        cases = report["acceptance_cases"]
        validate_cases(cases, {case["tool"] for case in cases}, require_all_tools=True)
        for case in cases:
            require(case["name"] not in merged, f"Duplicate acceptance case: {case['name']}")
            merged[case["name"]] = case
        name = f"reports/mcp-acceptance-{module}.json"
        require(name != MERGED, "Module 'cases' conflicts with the merged acceptance path")
        outputs[name] = cases
    if complete:
        cases = read_json(artifact(root, MERGED))
        check_equal({case["name"]: case for case in cases}, merged, MERGED)
    derived(root, outputs, check_only=complete)


def handoff(root, phase):
    if phase == "scanner":
        filtered = selection(read_json(artifact(root, SCANNER)))
        derived(root, {FILTERED: filtered})
        return {"included_sources": len(filtered["tutorials"])}

    if phase == "extraction":
        # The harness uses existence as a stage marker, even for a truncated manifest.
        path = artifact(root, MANIFEST)
        if path.exists():
            require(path.stat().st_nlink == 1, f"Unsafe manifest: {path}")
            path.unlink()
        _, tasks = current_runs(root, phase)
        publish(path, tasks)
    else:
        current, tasks = current_runs(root, phase)
        verify_reports(root, current, tasks, complete=phase == "complete")
    return {"tasks": tasks}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=("scanner", "extraction", "verification", "complete"))
    args = parser.parse_args(argv)
    result = {"phase": args.phase, "success": False}
    try:
        result.update(handoff(args.project_root.resolve(strict=True), args.phase))
        result["success"] = True
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RuntimeError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(result))
    return 0 if result["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
