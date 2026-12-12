# Segmentation preferences

The preference file is project state, not product code:

```
<project>/.mira/segmentation/preferences.json
```

It stores only the choices that are normally identical across runs. `task` and
`roi_subset` are deliberately not persisted as defaults because they change
with the question.

## Schema

| Field | Type | Product default | Meaning |
|---|---|---|---|
| `schema_version` | int | `1` | Bump when the schema changes. |
| `device` | string | `gpu` | `gpu`, `cpu` or `mps`. |
| `speed` | string | `fast` | `standard`, `fast` or `fastest`. |
| `statistics` | bool | `true` | Write `statistics.json`. |
| `multilabel` | bool | `true` | Combine per-class masks after the run. |
| `keep_per_class_masks` | bool | `true` | Keep the original per-class masks. |
| `output_root` | string | `outputs/segmentation` | Relative to the project unless absolute. |
| `preview` | bool | `false` | Generate a preview image after the run. |
| `locale` | string | `auto` | `auto`, `zh` or `en`. |
| `updated_at` | string | — | ISO timestamp, written by the agent. |
| `last_used` | object | — | Last `task`/`roi_subset` and timestamp; suggestion only. |

The defaults above are also the values to propose when the file is missing.

## Confirmation protocol

### First use in a project

1. Read the file once. If it is missing or unreadable, build the default object
   immediately. Do not retry the read, search for other copies, or inspect the
   directory again in the same turn.
2. Show one `ask_user` card:
   - `context_markdown`: a small table of `device`, `speed`, `statistics`,
     `multilabel`, `keep_per_class_masks`, `output_root`, `preview`, with one
     short explanation per row.
   - question: "这套通用参数可以吗？"
   - options: `沿用这套（推荐）`, `修改多项`, `全部重置`.
   - `allow_custom=true`.
3. If the user chooses `修改多项`, ask one `kind: "multi"` question listing the
   fields as options. Then ask the value of each selected field, one field per
   call. Do not ask a separate yes/no question for every field.
4. Write the file only after the user confirms.

### Later runs in the same project

1. Read the file once. If it disappeared or became unreadable, fall back to the
   defaults and continue; do not loop on the read.
2. Show one card with the saved values and the last used `task`/`roi_subset`
   as suggestions.
3. options: `沿用（推荐）`, `改多项`, `重设`.
4. `改多项` uses one `kind: "multi"` question to select fields, then one
   value question per selected field. `重设` starts from the defaults.

### One-off versus default

When the user changes a value mid-flow, ask one follow-up:

- `只这次用`
- `以后都这样`

Only the second writes to the preferences file.

## Missing or corrupt file

- Missing: treat as first use; do not create silently, and do not retry the
  read. The defaults in `SKILL.md` are immediately usable.
- Invalid JSON or wrong types: tell the user, show the defaults, ask whether to
  rewrite. Never delete user data without asking. Do not repeatedly re-read the
  same corrupt file while waiting for the answer.
- Unknown extra fields: preserve them when rewriting.
- `schema_version` too new: do not overwrite; ask the user.

## Environment guidance (generic)

These belong in the MCP server configuration, not in the preferences file.
Never hardcode a specific machine's IP, proxy or weights path.

- **GPU pinning**: set `CUDA_VISIBLE_DEVICES` to the desired index (default
  recommendation: `"0"`). Setting it to an empty string hides the GPU; do not
  do that if the user wants GPU inference.
- **Proxy**: only when the user's network requires it. Set `HTTP_PROXY`,
  `HTTPS_PROXY` and `ALL_PROXY` to the user's own proxy URL. If downloads work
  without a proxy, leave these unset.
- **Weights**: the default is `~/.totalsegmentator/nnunet/results`. Set
  `TOTALSEG_WEIGHTS_PATH` only when the user wants a shared or custom weights
  directory. Quote the final path and confirm it exists.
- **Install/upgrade**: `uv tool install 'TotalSegmentator[mcp]==2.18.0'` and
  `uv tool upgrade totalsegmentator`. Do not use pip or conda.

Example generic server environment:

```json
{
  "env": {
    "CUDA_VISIBLE_DEVICES": "0"
  }
}
```

Add proxy or weights keys only after checking the user's environment.
