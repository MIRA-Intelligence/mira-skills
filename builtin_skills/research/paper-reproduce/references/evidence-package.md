# Evidence package template and verdict rubric

## Default tolerances

Set the tolerance per claim in `plan.md` before running. Defaults when the paper gives no better basis:

| Kind of result | Reproduced if |
|---|---|
| Deterministic computation (counts, fixed-seed outputs) | exact, or relative difference ≤ 1% |
| Performance metric (AUC, accuracy, correlation, R²) | absolute difference ≤ 0.02, or within the paper's reported CI/SD |
| Effect size or fold change | same sign and relative difference ≤ 10% |
| p-value / significance | same side of the paper's threshold; report both values |
| Ranking or selection (top genes, best method) | same top item, and overlap ≥ 70% of the top-k the paper lists |
| Figure without numbers | the qualitative pattern the text describes is visible in the reproduced plot |

Stochastic methods: compare the paper's value with the mean over seeds and report the spread; "reproduced" needs the published value inside the seed range or the tolerance above.

## `evidence.md` layout

```markdown
# Reproduction evidence: <paper title> (<DOI>)

Server: <name> (USAGE.md commit <sha>, bundle <name>, local | hosted)
Data: <dataset, source, version; substitutes marked>
Plan: reproduction/plan.md (tolerances fixed <date>)

## Claims

| # | Claim (where) | Published | Reproduced | Deviation | Status |
|---|---|---|---|---|---|
| C1 | ... (Fig. 2b) | AUC 0.91 | AUC 0.897 | −0.013 (−1.4%) | reproduced |

## C1 details

- Tool calls (in order), each with full parameters:
  `mcp_tissue_predict_gene_expression_spage({"spatial_h5ad_path": "...", "random_seed": 444, ...})`
- Output files: `reproduction/outputs/c1/...`
- Where the reproduced number comes from: file + column/line
- Notes: failures and fixes, seeds and spread, data substitutes

## Review

(critic thread summary in team mode, or the self-review in single-agent mode)
```

## Review checklist (critic or self-review)

For every claim:

1. The published value matches the paper exactly (re-read the page, figure or table).
2. The parameters match the paper's methods (or the reference run); a claim marked not reproduced was rerun with every parameter that could be matched, and any remaining difference is listed with a reason.
3. The tolerance was set in `plan.md` before the run and not changed after.
4. The reproduced value is present in the cited output file (open it).
5. The status follows the rubric; "partially" and "not testable" state what is missing.
6. Data substitutes and server limitations (deferred tools) are stated.
7. No step reimplemented the method outside the server's tools.
