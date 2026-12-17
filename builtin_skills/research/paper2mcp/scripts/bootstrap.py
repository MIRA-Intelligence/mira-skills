#!/usr/bin/env python3
"""Deterministic Stage 0 bootstrap script for Paper2MCP.

Performs all Stage 0 setup in 1 call:
1. Create project directory structure (.pipeline, repo, notebooks, src/tools,
   tests/{code,data,results,logs,summary}, reports, tmp/{inputs,outputs}, dist).
2. Clone or copy the target repository into repo/<repo-name> and pin either the
   full 40-char lowercase Git commit SHA or a source_tree SHA-256 fingerprint
   compatible with verify_workflow.py.
3. Create an isolated project venv (<project_root>/<repo-name>-env) unless
   --skip-venv is passed.
4. Detect route (python/r/cli) and hardware accelerator, writing .pipeline/language.json.
5. Write Stage 0 markers (.pipeline/project_setup_done, source_setup_done,
   workspace_setup_done) and initialize schema-1 reports/agent-runs.json.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from verify_workflow import resolve, tree_digest


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _infer_repo_name(repo_source: str, explicit_name: str = "") -> str:
    if explicit_name.strip():
        return re.sub(r"[^A-Za-z0-9._-]+", "-", explicit_name.strip()).strip("-") or "repo"
    cleaned = repo_source.strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    tail = cleaned.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"[^A-Za-z0-9._-]+", "-", tail).strip("-") or "repo"


def _detect_route(repo_dir: Path, requested: str) -> str:
    req = requested.strip().lower()
    if req in {"python", "r", "cli"}:
        return req
    py_hits = sum(
        1
        for pat in ("pyproject.toml", "setup.py", "requirements.txt", "*.py", "**/*.py")
        if next(repo_dir.glob(pat), None) is not None
    )
    r_hits = sum(
        1
        for pat in ("DESCRIPTION", "NAMESPACE", "*.R", "**/*.R")
        if next(repo_dir.glob(pat), None) is not None
    )
    if py_hits >= r_hits and py_hits > 0:
        return "python"
    if r_hits > 0:
        return "r"
    return "cli"


def _detect_hardware() -> dict[str, Any]:
    sys_name = platform.system()
    machine = platform.machine()
    accel = "cpu"
    if sys_name == "Darwin" and machine == "arm64":
        accel = "mps"
    elif shutil.which("nvidia-smi"):
        accel = "cuda"
    return {
        "platform": sys_name,
        "machine": machine,
        "python": platform.python_version(),
        "accelerator": accel,
    }


def _git_head_sha(repo_dir: Path) -> str | None:
    if not (repo_dir / ".git").exists():
        return None
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    sha = proc.stdout.strip().lower()
    if proc.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        return sha
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic Paper2MCP Stage 0 bootstrap.")
    parser.add_argument("--project-dir", default="")
    parser.add_argument("--repo-source", required=True)
    parser.add_argument("--repo-name", default="")
    parser.add_argument("--route", default="auto")
    parser.add_argument("--skip-venv", action="store_true")
    args = parser.parse_args()

    workspace = Path(os.environ.get("MIRA_HARNESS_WORKSPACE") or os.getcwd()).expanduser().resolve(strict=False)
    repo_name = _infer_repo_name(args.repo_source, args.repo_name)
    if args.project_dir.strip():
        raw_proj = Path(args.project_dir).expanduser()
        project_root = (raw_proj if raw_proj.is_absolute() else (workspace / raw_proj)).resolve(strict=False)
    else:
        project_root = (workspace / f"{repo_name}-mcp").resolve(strict=False)
    if not project_root.is_relative_to(workspace) or repo_name in {".", ".."}:
        parser.error("Choose a project inside the active workspace and a valid repository name.")
    repo_dest = resolve(project_root, f"repo/{repo_name}")
    local_src = Path(args.repo_source).expanduser()
    if local_src.is_dir() and repo_dest.is_relative_to(local_src.resolve()) and not repo_dest.exists():
        parser.error("The destination must not be inside the source checkout.")

    # 1. Create required project layout.
    subdirs = (
        ".pipeline",
        "repo",
        "notebooks",
        "src/tools",
        "tests/code",
        "tests/data",
        "tests/results",
        "tests/logs",
        "tests/summary",
        "reports",
        "tmp/inputs",
        "tmp/outputs",
        "dist",
    )
    for rel in subdirs:
        resolve(project_root, rel).mkdir(parents=True, exist_ok=True)
    now = _utc_now()
    resolve(project_root, ".pipeline/project_setup_done").write_text(f"{now}\n", encoding="utf-8")

    # 2. Setup source repository under repo/<repo_name>.

    if not repo_dest.exists():
        if local_src.exists() and local_src.is_dir():
            if (local_src / ".git").exists():
                proc = subprocess.run(
                    ["git", "clone", "--", str(local_src), str(repo_dest)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode != 0:
                    print(f"git clone failed: {proc.stderr.strip() or proc.stdout.strip()}", file=sys.stderr)
                    return 1
            else:
                shutil.copytree(local_src, repo_dest, symlinks=True)
        else:
            proc = subprocess.run(
                ["git", "clone", "--depth", "1", "--", args.repo_source.strip(), str(repo_dest)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                print(f"git clone failed: {proc.stderr.strip() or proc.stdout.strip()}", file=sys.stderr)
                return 1

    commit_sha = _git_head_sha(repo_dest)
    repo_record: dict[str, Any] = {"url": args.repo_source.strip()}
    if commit_sha:
        repo_record["commit"] = commit_sha
    else:
        repo_record["source_tree"] = {
            "path": f"repo/{repo_name}",
            "sha256": tree_digest(repo_dest),
        }

    resolve(project_root, ".pipeline/source_setup_done").write_text(
        json.dumps(
            {
                "repo_source": args.repo_source.strip(),
                "repo_path": f"repo/{repo_name}",
                "commit": commit_sha,
                "recorded_at": now,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # 3. Create isolated project venv unless skipped.
    route = _detect_route(repo_dest, args.route)
    env_dir = resolve(project_root, f"{repo_name}-env")
    project_python = env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not args.skip_venv and route == "python" and not project_python.exists():
        uv_bin = shutil.which("uv")
        if uv_bin:
            proc = subprocess.run([uv_bin, "venv", "--python", sys.executable, str(env_dir)], capture_output=True, text=True, check=False)
        else:
            proc = subprocess.run([sys.executable, "-m", "venv", str(env_dir)], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            print(f"Failed to create project venv: {proc.stderr.strip() or proc.stdout.strip()}", file=sys.stderr)
            return 1

    # 4. Write .pipeline/language.json & workspace_setup_done.
    lang_payload = {
        "route": route,
        "repo_name": repo_name,
        "project_env": str(env_dir) if env_dir.exists() else None,
        "project_python": str(project_python) if project_python.exists() else None,
        "hardware": _detect_hardware(),
        "recorded_at": now,
    }
    resolve(project_root, ".pipeline/language.json").write_text(
        json.dumps(lang_payload, indent=2) + "\n",
        encoding="utf-8",
    )
    # 5. Initialize schema-1 reports/agent-runs.json if absent.
    runs_path = resolve(project_root, "reports/agent-runs.json")
    if not runs_path.exists():
        initial_state = {
            "schema_version": 1,
            "route": route,
            "repository": repo_record,
            "tutorials": [],
            "exclusions": [],
            "runs": [],
        }
        runs_path.write_text(json.dumps(initial_state, indent=2) + "\n", encoding="utf-8")
    resolve(project_root, ".pipeline/workspace_setup_done").write_text(f"{now}\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "project_root": str(project_root),
                "repo_name": repo_name,
                "repo_path": str(repo_dest),
                "commit": commit_sha,
                "route": route,
                "project_env": str(env_dir) if env_dir.exists() else None,
                "project_python": str(project_python) if project_python.exists() else None,
                "markers_written": [
                    ".pipeline/project_setup_done",
                    ".pipeline/source_setup_done",
                    ".pipeline/workspace_setup_done",
                ],
                "next_stage": "Spawn assignment='environment' and assignment='scanner' concurrently, then wait_subagents.",
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
