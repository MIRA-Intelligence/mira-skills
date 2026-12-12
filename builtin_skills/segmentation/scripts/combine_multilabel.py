#!/usr/bin/env python3
"""Combine per-class TotalSegmentator masks into one multilabel NIfTI.

The official TotalSegmentator MCP writes one binary mask per class. This script
recreates the single-file multilabel output (label index = class index) using
the ``classes`` mapping returned by ``run_segmentation``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import nibabel as nib
import numpy as np


def load_classes(value: str) -> dict[int, str]:
    path = Path(value).expanduser()
    if path.is_file():
        raw = json.loads(path.read_text(encoding="utf-8"))
    else:
        raw = json.loads(value)
    if not isinstance(raw, dict):
        raise SystemExit("--classes must be a JSON object mapping index -> name")
    classes: dict[int, str] = {}
    for key, name in raw.items():
        try:
            index = int(key)
        except (TypeError, ValueError):
            raise SystemExit(f"class index is not an integer: {key!r}")
        classes[index] = str(name)
    if not classes:
        raise SystemExit("--classes is empty")
    if max(classes) > 65535:
        raise SystemExit("class index exceeds uint16 range")
    return classes


def pick_reference(masks_dir: Path, explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise SystemExit(f"reference mask not found: {path}")
        return path
    candidates = sorted(masks_dir.glob("*.nii.gz"))
    if not candidates:
        raise SystemExit(f"no .nii.gz masks in {masks_dir}")
    return candidates[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--masks-dir", required=True, help="Directory of per-class masks.")
    parser.add_argument(
        "--classes",
        required=True,
        help="JSON object {index: name}, or a path to a JSON file with that object.",
    )
    parser.add_argument("--output", required=True, help="Output multilabel .nii.gz.")
    parser.add_argument("--reference", default=None, help="Reference mask; defaults to the first mask.")
    parser.add_argument("--label-map", default=None, help="Label map JSON path.")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    masks_dir = Path(args.masks_dir).expanduser().resolve()
    if not masks_dir.is_dir():
        raise SystemExit(f"masks dir not found: {masks_dir}")
    classes = load_classes(args.classes)

    output = Path(args.output).expanduser().resolve()
    if output.exists() and not args.overwrite:
        raise SystemExit(f"output exists (use --overwrite): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    reference = pick_reference(masks_dir, args.reference)
    ref_img = nib.load(str(reference))
    ref_shape = ref_img.shape[:3]
    ref_affine = ref_img.affine

    combined = np.zeros(ref_shape, dtype=np.uint16)
    used: dict[int, str] = {}
    for index, name in sorted(classes.items()):
        mask_path = masks_dir / f"{name}.nii.gz"
        if not mask_path.is_file():
            print(f"WARN missing mask, leaving label {index} empty: {mask_path}", file=sys.stderr)
            continue
        mask_img = nib.load(str(mask_path))
        if mask_img.shape[:3] != ref_shape:
            raise SystemExit(
                f"shape mismatch: {mask_path} {mask_img.shape[:3]} != {ref_shape} ({reference})"
            )
        if not np.allclose(mask_img.affine, ref_affine, atol=1e-4):
            raise SystemExit(f"affine mismatch: {mask_path} vs {reference}")
        data = mask_img.get_fdata()
        if data.ndim > 3:
            data = data[..., 0]
        combined[data > 0.5] = index
        used[index] = name

    nib.save(nib.Nifti1Image(combined, ref_affine), str(output))

    if args.label_map:
        label_map_path = Path(args.label_map).expanduser().resolve()
    else:
        stem = output.name
        if stem.endswith(".nii.gz"):
            stem = stem[: -len(".nii.gz")]
        elif stem.endswith(".nii"):
            stem = stem[: -len(".nii")]
        label_map_path = output.with_name(stem + "_labels.json")
    label_map_path.write_text(
        json.dumps({str(k): v for k, v in used.items()}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "output": str(output),
                "label_map": str(label_map_path),
                "labels": used,
                "reference": str(reference),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
