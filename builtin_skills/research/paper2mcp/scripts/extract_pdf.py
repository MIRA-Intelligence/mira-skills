#!/usr/bin/env python3
"""Deterministic PDF text extraction and repository URL detection for Paper2MCP."""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

_REPO_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:github\.com|gitlab\.com|codeberg\.org|bitbucket\.org)/"
    r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",
    re.IGNORECASE,
)


def _clean_repo_url(url: str) -> str:
    cleaned = url.rstrip(".,;:)]}>'\"")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    return cleaned


def _extract_with_pypdf(pdf_path: Path) -> tuple[str, int, list[str]] | None:
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]
    except ImportError:
        return None
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(str(pdf_path))
    pages: list[str] = []
    uris: list[str] = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
        annots = page.get("/Annots") or []
        for annot in annots:
            try:
                obj = annot.get_object()
                action = obj.get("/A") if hasattr(obj, "get") else None
                uri = action.get("/URI") if hasattr(action, "get") else None
                if uri:
                    uris.append(str(uri))
            except Exception:
                continue
    return "\n\n".join(pages), len(reader.pages), uris


def _extract_with_pymupdf(pdf_path: Path) -> tuple[str, int, list[str]] | None:
    try:
        import fitz  # type: ignore[import-not-found]
    except ImportError:
        return None
    with fitz.open(str(pdf_path)) as doc:
        pages: list[str] = []
        uris: list[str] = []
        for page in doc:
            pages.append(page.get_text("text") or "")
            for link in page.get_links() or []:
                uri = link.get("uri")
                if uri:
                    uris.append(str(uri))
        return "\n\n".join(pages), len(pages), uris


def _extract_with_pdftotext(pdf_path: Path) -> tuple[str, int, list[str]] | None:
    binary = shutil.which("pdftotext")
    if not binary:
        return None
    proc = subprocess.run([binary, str(pdf_path), "-"], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None
    text = proc.stdout
    page_count = max(1, text.count("\f"))
    return text, page_count, []


def _extract_with_uv_pypdf(pdf_path: Path) -> tuple[str, int, list[str]] | None:
    uv_bin = shutil.which("uv")
    if not uv_bin:
        return None
    snippet = (
        "import json, logging, sys; from pypdf import PdfReader; "
        "logging.getLogger('pypdf').setLevel(logging.ERROR); "
        "r = PdfReader(sys.argv[1]); "
        "pages, uris = [], []; "
        "[pages.append(p.extract_text() or '') for p in r.pages]; "
        "print(json.dumps({'pages': len(pages), 'text': '\\n\\n'.join(pages), 'uris': uris}))"
    )
    proc = subprocess.run(
        [uv_bin, "run", "--with", "pypdf", "python", "-c", snippet, str(pdf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    payload = json.loads(proc.stdout)
    return str(payload.get("text") or ""), int(payload.get("pages") or 0), list(payload.get("uris") or [])


def extract_pdf_text(pdf_path: Path) -> tuple[str, int, list[str], str]:
    for backend_name, fn in (
        ("pypdf", _extract_with_pypdf),
        ("pymupdf", _extract_with_pymupdf),
        ("pdftotext", _extract_with_pdftotext),
        ("uv+pypdf", _extract_with_uv_pypdf),
    ):
        res = fn(pdf_path)
        if res is not None:
            text, pages, uris = res
            return text, pages, uris, backend_name
    raise RuntimeError(
        "No PDF extraction backend available (tried pypdf, pymupdf, pdftotext, uv+pypdf)."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract paper PDF text and detect repo URLs.")
    parser.add_argument("--pdf-path", required=True, help="Path to the PDF file.")
    parser.add_argument("--output-path", default="", help="Optional output text file path.")
    args = parser.parse_args()

    pdf_path = Path(args.pdf_path).expanduser().resolve(strict=False)
    if not pdf_path.is_file():
        print(f"PDF file not found: {pdf_path}", file=sys.stderr)
        return 1

    workspace = Path(os.environ.get("MIRA_HARNESS_WORKSPACE") or os.getcwd()).expanduser().resolve(strict=False)
    if args.output_path.strip():
        out_path = Path(args.output_path).expanduser()
        if not out_path.is_absolute():
            out_path = workspace / out_path
        out_path = out_path.resolve(strict=False)
    else:
        out_path = (workspace / "paper_text.txt").resolve()
    if not out_path.is_relative_to(workspace) or out_path == pdf_path:
        parser.error("Choose a separate text output inside the active workspace.")

    text, pages, uris, backend = extract_pdf_text(pdf_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")

    # Join line-wrapped URLs (common in academic 2-column / LNCS PDFs) and check PDF URI annotations.
    joined_text = re.sub(r"(https?://\S*[/-])\s*\n\s*(\S+)", r"\1\2", text)
    candidates = [*uris, *_REPO_URL_RE.findall(joined_text)]

    seen: set[str] = set()
    repo_urls: list[str] = []
    for raw in candidates:
        for match in _REPO_URL_RE.findall(raw):
            cleaned = _clean_repo_url(match)
            low = cleaned.lower()
            if low not in seen:
                seen.add(low)
                repo_urls.append(cleaned)

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    preview = "\n".join(lines[:40])[:2000]

    print(
        json.dumps(
            {
                "status": "ok",
                "pdf_path": str(pdf_path),
                "output_path": str(out_path),
                "backend": backend,
                "pages": pages,
                "characters": len(text),
                "detected_repo_urls": repo_urls,
                "preview": preview,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
