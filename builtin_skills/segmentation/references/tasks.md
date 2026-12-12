# Task and class selection

Always confirm names with `list_all_tasks`, `get_task_details`,
`list_all_classes` and `get_class_options`. The tables below are a starting
point, not a substitute for the registry returned by the server.

## Common tasks

| Task | Modality | Typical use | Notes |
|---|---|---|---|
| `total` | CT | Whole-body organs, bones, vessels | The broad CT task. |
| `total_mr` | MR | Whole-body organs (about 50 classes) | The broad MR task. |
| `body_mr` | MR | Body/truncation mask | Small class set, robust on thick slices. |
| `vertebrae_mr` | MR | Vertebrae | Thin structures; thick slices limit accuracy. |
| `liver_segments_mr` | MR | Liver segments | Needs the whole liver in the FOV. |
| `liver_lesions_mr` | MR | Liver lesions | Needs high in-plane resolution and thin slices. |
| `tissue_types_mr` | MR | Tissue classes | Usually license-gated; check `license_required`. |
| `thigh_shoulder_muscles_mr` | MR | Thigh/shoulder muscles | Needs the relevant anatomy in the FOV. |

Use `get_task_details` for the exact class list and license requirement of any
task before recommending it.

## Speed and weights

`speed` selects different nnU-Net models and resampling:

| Task | `standard` | `fast` | `fastest` |
|---|---|---|---|
| `total` (CT) | 291–295, 1.5 mm | 297, 3 mm | 298, 6 mm |
| `total_mr` | 850 + 851, 1.5 mm | 852, 3 mm | 853, 6 mm |
| `body_mr` | 597, 1.5 mm | 598, 6 mm | not available |

Guidance:

- `fast` is the product default: good speed/quality balance.
- `standard` when boundaries, morphology, small structures or precise
  quantification matter.
- `fastest` only for throughput on large cohorts where coarse masks suffice.

The first run of a task downloads its weights; this can look like a stall. See
`troubleshooting.md`.

## `roi_subset`

`roi_subset` is a list of **exact class names**, not a spatial ROI and not a
bounding box.

- It only works for tasks whose name starts with `total`.
- It filters the output masks and `statistics.json` to those classes.
- It triggers a rough segmentation pass used to crop the main model.
- For MR tasks, that rough pass uses the 3 mm model (852), because 6 mm is too
  coarse; mention the extra time.
- Omit it to segment every class of the task.
- Example: `["liver", "spleen", "kidney_left", "kidney_right"]`.
- When asking the user which classes to include, use one `ask_user` question
  with `kind: "multi"` and return the selected values as a list.

If the user asks for a spatial region (for example "only the upper abdomen"),
explain that `roi_subset` selects classes, not space; the model decides the
crop from the rough segmentation.

## Choosing a task from the data

Use these signals, in this order:

1. **Modality** from `get_modality` or the image header.
2. **Anatomy requested** by the user, mapped to class names.
3. **FOV**: structures outside the scan cannot be segmented; a zero volume is
   often correct.
4. **Spacing and slice thickness**: very thick slices make small structures
   and thin boundaries unreliable.
5. **License**: if `license_required` is true and no license is configured,
   stop and tell the user before planning.

Prefer a focused task plus `roi_subset` over a broad task when the user only
needs a few structures.
