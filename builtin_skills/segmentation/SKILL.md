---
name: segmentation
description: "Segment CT/MR images with the official TotalSegmentator MCP: organs, bones, vessels, body composition, one scan or a cohort. Covers task/class selection, parameter confirmation, GPU runs, and multilabel post-processing."
when_to_use: "TotalSegmentator, organ segmentation, CT/MR anatomy, organ volumes, multilabel masks"
metadata:
  scenarios: ["Segment organs on a CT or MR scan", "Choose a TotalSegmentator task for a body region", "Run a cohort through the official TotalSegmentator MCP", "Combine per-class masks into one multilabel NIfTI"]
---

# Segmentation (official TotalSegmentator MCP)

Drive the `totalsegmentator-official` MCP server. It wraps TotalSegmentator
2.18.0 and exposes eight tools:

| Tool | Use |
|---|---|
| `get_modality` | Predict CT or MR from the image. |
| `detect_contrast_phase` | CT contrast phase. Slow: it runs a segmentation internally. Skip unless phase matters. |
| `estimate_body_statistics` | Weight/height/BMI/BSA estimate. Only when asked. |
| `list_all_tasks` | All task names, grouped by modality. |
| `get_task_details` | License, classes and metadata for candidate tasks. |
| `list_all_classes` | All class names, grouped by modality. |
| `get_class_options` | Which tasks output a requested class. |
| `run_segmentation` | Run one segmentation. |

In the tool list these appear as `mcp_totalsegmentator-official_<tool>`.

`run_segmentation` takes exactly: `input_path`, `output_path`, `task`,
`device` (`gpu`/`cpu`/`mps`), `speed` (`standard`/`fast`/`fastest`),
`roi_subset` (list of exact class names, or omit it), and `statistics` (bool).
It does **not** expose `multilabel`; see "Multilabel output" below.

Never call the `TotalSegmentator` CLI directly. Never install it with
pip/conda: it is a uv tool managed by MIRA.

## Hard rules

- Ask exactly one question per `ask_user` call. The tool rejects more.
- When more than one option can apply, use `kind: "multi"` and return an array.
  Use it for "which parameters to change" and "which classes to include"
  instead of asking a separate yes/no question for each item.
- Use `context_markdown` for tables and summaries; never dump raw JSON.
- Use the user's language for questions and explanations, but keep canonical
  English task/class/parameter names, e.g. `total_mr`（MR 全身）,
  `roi_subset`（分割类别子集）.
- Read project preferences at most once per turn. If the file is missing or
  unreadable, use the defaults below immediately and continue; never retry the
  same read in a loop. Ask once, then reuse.
- Re-confirm only `task` and `roi_subset` on later runs.
- Show the final plan and get confirmation before `run_segmentation`.
- Prefer GPU. Default `device=gpu`, `speed=fast`, `statistics=true`.
- Default to one GPU (`CUDA_VISIBLE_DEVICES=0`). Do not spread across GPUs.

## Project preferences

Path: `<project>/.mira/segmentation/preferences.json`.

Defaults when the file is missing:

```json
{
  "schema_version": 1,
  "device": "gpu",
  "speed": "fast",
  "statistics": true,
  "multilabel": true,
  "keep_per_class_masks": true,
  "output_root": "outputs/segmentation",
  "preview": false,
  "locale": "auto"
}
```

The read/write protocol, one-off versus default rules, corrupt-file handling,
and generic environment guidance (proxy, weights, GPU pinning) are in
`references/preferences.md`.

Missing file is a normal first-run state, not an error to investigate: do not
run `cat`, `ls`, `find` or any other command on the preferences path more than
once in a turn. The defaults above are already the answer.

## Workflow

### 1. Discover the input

Accept a NIfTI file, a folder containing exactly one DICOM series, or a zip of
that folder. A raw hospital export is usually none of these.

- Inspect the path with filesystem tools; do not guess.
- Summarize what you found: files or subjects, modality, matrix, spacing, FOV,
  and whether several series are present.
- Ask one question: is this the right input, or should the user point to a
  different file/series?

### 2. Choose the task

- If the modality is unclear, call `get_modality`.
- Call `list_all_tasks`, then `get_task_details` for candidates.
- Recommend two or three tasks based on modality, body region, FOV and
  spacing. Explain the trade-offs in one or two lines each.
- Ask one question: which task to use. `references/tasks.md` has the common
  mappings and caveats.
- If `license_required` is true and no license is configured, say so before
  planning the run.

### 3. Choose the classes

- Validate names with `list_all_classes` and `get_class_options`.
- `roi_subset` is a **class filter**, not a spatial ROI. It only works for
  tasks whose name starts with `total`.
- For MR tasks, `roi_subset` makes TotalSegmentator run a 3 mm crop model
  first; mention the extra time.
- Ask one `kind: "multi"` question with a recommended subset; allow a custom
  answer. The answer is a list of class names.

### 4. Build and confirm the plan

Show a compact table:

- input path and modality
- task and classes
- device and speed
- statistics on/off
- output directory
- whether this task's weights are already cached

Ask one question: start, edit the plan, or cancel.

### 5. Run

Before calling `run_segmentation`, ensure the output directory exists:

```bash
mkdir -p <output_path>
```

The official TotalSegmentator MCP 2.18.0 does not reliably create the output
directory before writing `statistics.json`; without it the run fails with a
generic MCP error and leaves no output.

Call `run_segmentation` with the resolved arguments. If it fails:

- read the error,
- explain the likely cause in plain language,
- ask how to proceed.

On a first run for a task, weights may download and the call can look stalled.
See `references/troubleshooting.md`.

### 6. Multilabel output

The official MCP always writes one mask per class. When `multilabel` is true,
combine them after the run:

```bash
uv run --no-project --with nibabel --with numpy python \
  "${MIRA_SKILL_DIR}/scripts/combine_multilabel.py" \
  --masks-dir <output_dir> \
  --classes '<classes JSON from the run result>' \
  --output <output_dir>/segmentation_multilabel.nii.gz
```

- The run result contains `classes` as `{index: name}`; pass that object as
  `--classes`.
- The script writes `segmentation_multilabel_labels.json` next to the output.
- If `keep_per_class_masks` is true, keep the original masks; otherwise delete
  them only after the combine succeeds.
- If `roi_subset` was used, the multilabel file contains only those classes.

### 7. Report

- Read `statistics.json` from the output directory.
- Summarize volumes and mean intensities for the requested classes.
- Flag classes that may be cut off by the scan boundaries; a zero volume can
  mean "outside the FOV", not "algorithm failure".
- Offer a preview image. Previews are post-processing, not an MCP parameter.

## GPU lifecycle

- The segmentation itself runs in a subprocess that exits after the call, so
  the model's GPU memory is released.
- The long-lived MCP server keeps a small CUDA context. `CUDA_VISIBLE_DEVICES=0`
  keeps that context on one GPU.
- Do not promise zero residual memory unless the server is restarted or a
  wrapper replaces the official startup probe.

## References

- `references/preferences.md` — preferences schema, confirmation protocol,
  generic environment setup.
- `references/tasks.md` — task selection, class names, speed and weight mapping.
- `references/troubleshooting.md` — weight downloads, GPU/NVML, FOV and
  statistics caveats.
