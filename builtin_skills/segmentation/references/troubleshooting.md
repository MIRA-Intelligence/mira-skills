# Troubleshooting

## The first run looks like a stall

TotalSegmentator downloads model weights on the first run of a task. The MCP
call can sit for minutes with no output because the download has no progress
display and no read timeout.

Check:

- `~/.totalsegmentator/nnunet/results/` for a `Dataset*` folder.
- A `tmp_download_file.zip` of 0 bytes in that directory.
- An open connection to GitHub from the subprocess.

What to do:

1. If the network is slow but working, wait; a first run can take several
   minutes.
2. If the network requires a proxy, set `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY`
   in the MCP server environment to the user's own proxy. Do not hardcode a
   proxy for other users.
3. Pre-download the release zip with resume and retry, then extract it into
   `~/.totalsegmentator/nnunet/results/`:

   ```bash
   curl -L -C - --retry 10 --retry-delay 5 --retry-all-errors \
     -o Dataset<id>_<name>.zip \
     "https://github.com/wasserth/TotalSegmentator/releases/download/<version>/Dataset<id>_<name>.zip"
   unzip -t Dataset<id>_<name>.zip
   unzip -o Dataset<id>_<name>.zip -d ~/.totalsegmentator/nnunet/results/
   ```

   Get `<version>` and the exact filename from the installed package's
   `totalsegmentator/libs.py` (`TASK_ID_WEIGHTS_CONFIGS`), not from memory.
4. Or call the downloader directly in the TotalSegmentator environment:

   ```bash
   uv run --no-project --with "TotalSegmentator[mcp]==2.18.0" python -c \
     "from totalsegmentator.libs import download_pretrained_weights; [download_pretrained_weights(t) for t in (<ids>)]"
   ```

   Task IDs are defined in `totalsegmentator/map_tasks_config.py`.

## GPU seems unavailable

- `nvidia-smi` can fail with `Failed to initialize NVML: Driver/library
  version mismatch` while `torch.cuda.is_available()` is still true. The
  userland NVML and the kernel driver differ; update or reboot to fix, but it
  is not necessarily why a segmentation failed.
- Check `torch.cuda.is_available()` in the environment that runs
  TotalSegmentator before concluding the GPU is unusable.
- The MCP server itself opens the visible GPU devices at startup. Set
  `CUDA_VISIBLE_DEVICES=0` to keep it on one GPU.
- The segmentation subprocess exits after the run and releases its memory.
  The long-lived MCP server keeps a small CUDA context; do not promise zero
  residual memory unless the server is restarted or replaced by a wrapper.

## Zero volumes or missing organs

A zero volume often means the structure was outside the FOV, not that the
algorithm failed.

- Check the scan coverage and slice thickness.
- Check whether the expected class is in the task's class list.
- For very thick slices, small structures and thin boundaries are unreliable.
- State this explicitly in the report; do not silently treat zero as a defect.

## Statistics warnings

`statistics.json` may include structures cut off by the scan boundaries. The
output does not mark which structures are incomplete. Mention this when the
user asks for quantitative volumes.

## Output directory

The official TotalSegmentator MCP 2.18.0 does **not** reliably create
`output_path` before TotalSegmentator writes `statistics.json`. If the
directory is missing, the run can fail before inference with:

```text
FileNotFoundError: .../<output_path>/statistics.json
```

The MCP protocol may only expose this as `Error executing tool
run_segmentation` with no detail. Before every run, create the directory:

```bash
mkdir -p <output_path>
```

Then retry the same call. A missing output directory is not evidence of a GPU,
NVML, task-name or parameter problem. If the directory already exists, check
permissions and the parent path instead.

## Multilabel combine fails

The combine script expects:

- one `<class>.nii.gz` per class in `--masks-dir`;
- a `classes` object from the run result, `{index: name}`;
- matching shape and affine across masks.

Common errors:

- `missing mask`: the class was not produced (for example, it was outside the
  FOV); the script warns and continues.
- `shape mismatch` or `affine mismatch`: masks came from different runs or
  spaces; do not combine them.
- `ModuleNotFoundError: nibabel`: run the script with
  `uv run --no-project --with nibabel --with numpy python ...`.

The script writes a label map next to the output so the indices remain
interpretable.
