# Contribution table

Generated from the Git history of the integration branches. Nothing here is estimated: every number comes from the commands in [How this was produced](#how-this-was-produced). The author should check the row and sign at the end.

**Snapshot:** `origin/dev` at `538984c` and `origin/main` at `d95100b`, taken 6 December 2026 after pull requests #20 to #29 merged (including #24, #25, #28 and #29) and before this document's own commit. `main` is an ancestor of `dev`. The closed demo PR #19 is not counted. No pull requests are open at this snapshot.

**This is a single-author project.** Both Git identities below are Eiman Wasim. `EimanW` is the primary GitHub account. `programmingeek` (and the `programminggeek` display-name variant, same email) is a second account Eiman used from a second machine to practise a two-person Git workflow — branch protection, pull-request review and approval gates — on this solo CS4032 project. Pull requests opened from the second account were approved by M Huzaima, a friend outside the team, not a project teammate; there is no second developer and no module ownership split between people.

## Summary

| Author | Modules | Commits | Lines changed (generated files excluded) |
| --- | --- | ---: | ---: |
| Eiman Wasim (`i243081@isb.nu.edu.pk` as `EimanW`; `138214021+programmingeek@users.noreply.github.com` as `programmingeek`/`programminggeek`) | M1 to M14 | 125 non-merge (161 with 36 merge commits) | +33,062 / -4,452 |

Key pull requests (merged): #1 verdict engine and shared schemas, #2 profile store, #3 gateway API, #4 web UI, #5 to #10 fake-mode, answer-resume, discover-stream and what-if fixes, #11 starter platform, #12 M10 QLoRA scorer, #13 tools and scouts, #14 knowledge base, ingestion and retrieval evaluation, #15 CI npm install-scripts fix, #16 orchestration layer, #17 M10 test-label review, #18 evidence calibration and verdict tuning, #20 scorer image hardening, #21 feasibility overlap fix, #22 ADR numbering, #23 README quickstart, #24 contribution table, #25 report data sheet, #26 tuned verdict floor, #27 Phase 4 platform delivery, #28 eval cohort and promotion safeguards, #29 final human-labelled verdict benchmark.

`git shortlog -sne origin/dev origin/main` reports 129 commits for Eiman Wasim and, for the same email address, 24 under the name `programmingeek` and 8 under the name `programminggeek` (32 in all). The second spelling is only a different display name on the same second account; both are the same author. Those totals include merge commits, which carry no lines. The table above lists non-merge commits so that every counted commit has a diff.

## Commits and lines by module

A commit is counted once per module it touches, so module rows add up to more than the totals. Files are assigned to modules by the path rules below. Lines are added / deleted, counted with `git log --numstat` over non-merge commits.

The breakdown below is kept **by GitHub account** (not by person — both columns are Eiman Wasim), because that is what the underlying Git history actually records and it is useful for seeing which modules were built from which machine.

**Generated and data files are excluded from every line count**, so large numbers reflect written code. Commit counts are not affected, because a commit that touched only excluded files still counts as a commit. Excluded paths:

- lock files: `package-lock.json` and any `*.lock`
- `services/scorer/security/` (Trivy JSON reports)
- `eval/results/` (evaluation results and saved captures)
- `jobs/finetune/results/` (fine-tuning results and generations)
- `jobs/finetune/data/` and `jobs/finetune/data_v2/` (generated training data)
- `eval/retrieval/*.json` and `eval/retrieval/*.jsonl` (benchmark data and results)
- `eval/finetune_ood.jsonl` and `eval/labelled/ideas.jsonl` (generated evaluation sets)

For transparency, the unfiltered totals are `EimanW` account +75,545 / -4,926 and second account +13,702 / -240. The excluded files account for `EimanW` account +52,570 / -692 and second account +3,615 / -22.

| Module | `EimanW` account commits | `EimanW` account lines | Second account commits | Second account lines |
| --- | ---: | ---: | ---: | ---: |
| M1 Gateway and UI | 13 | +5,545 / -255 | 4 | +138 / -29 |
| M2 Profile DB and cache | 11 | +2,401 / -130 | 0 | +0 / -0 |
| M3 Orchestrator | 13 | +1,426 / -65 | 1 | +2 / -1 |
| M4 Scouts | 2 | +50 / -7 | 2 | +754 / -0 |
| M5 Tool layer | 1 | +0 / -0 | 3 | +1,519 / -0 |
| M6 and M6i KB and ingestion | 2 | +1 / -1 | 12 | +2,632 / -34 |
| M7 Niche analyst | 7 | +281 / -23 | 0 | +0 / -0 |
| M8 Idea debate | 4 | +136 / -3 | 0 | +0 / -0 |
| M9 Validators | 14 | +857 / -47 | 0 | +0 / -0 |
| M10 Fine-tuned scorer | 34 | +3,609 / -1,012 | 0 | +0 / -0 |
| M11 Verdict engine | 4 | +1,036 / -3 | 1 | +22 / -5 |
| M12 Critic and guardrails | 4 | +139 / -5 | 0 | +0 / -0 |
| M13 AgenticOps and eval | 23 | +2,132 / -297 | 2 | +526 / -87 |
| M14 Platform and delivery | 13 | +524 / -22 | 12 | +3,421 / -62 |
| Shared schemas | 2 | +181 / -0 | 2 | +266 / -0 |
| Docs and other | 47 | +4,657 / -2,364 | 12 | +807 / -0 |

Path rules, first match wins:

| Module | Paths |
| --- | --- |
| M2 | `services/gateway/alembic*`, `src/models.py`, `src/repositories/`, `src/services/`, repository and service tests |
| M1 | the rest of `services/gateway/` and `services/ui/` |
| M3 | `services/orchestrator/`, `scripts/orchestration/`, `platform/orchestration/`, `config/orchestration*` |
| M4 | `services/scouts/` |
| M5 | `services/tools/`, `platform/acquisition/`, `docs/acquisition*` |
| M6 and M6i | `services/kb/`, `jobs/ingestion/`, `platform/kb/`, `eval/retrieval/`, `docs/knowledge-base*`, `docs/kb-corpus*` |
| M7, M8, M9, M12 | `services/analyst/`, `services/ideation/`, `services/validators/` with `rubrics/` and `prompts/`, `services/critic/` |
| M10 | `jobs/finetune/`, `services/scorer/`, `eval/finetune*` |
| M11 | `services/verdict/` |
| M13 | `services/agentops/`, `jobs/evaluation/`, `eval/labelled`, `eval/results`, `eval/fixtures`, eval scripts |
| M14 | `k8s/`, `Jenkinsfile`, `.github/`, `docker-compose.yml`, `scripts/platform/`, other `platform/` |
| Shared schemas | `shared/` |
| Docs and other | everything else, including `docs/`, `README.md` and repository configuration |

The module split of `services/gateway/` between M1 and M2 is a path rule chosen for this table. It is not recorded in the repository.

## Notes on attribution

- Commits are attributed by the Git author identity, which is the only authorship the history records. Some work was prepared with AI coding tools. Those tools and what they did are listed in [docs/ai-usage-log.md](ai-usage-log.md).
- The `EimanW` account's commits in M4, M5 and M6 are the initial repository layout (empty `.gitkeep` placeholders, commit `a0c454c`), for M4 one change to the scouts client, endpoint and a test made while integrating metrics and live scoring (commit `9b22b0a`), and for M6 a one-line link fix in `docs/knowledge-base.md` made when the ADRs were renumbered (pull request #22).
- The second account's seven commits under the display name `programminggeek` are from the same email address as its other 24 commits under `programmingeek`. Both are the same account and the same author.
- PR author is the GitHub account that opened the pull request, from `gh pr list`; this records which machine/account opened it, not a second person. PRs #1 to #10, #12, #16, #17, #18, #20 to #26 and #29 were opened from the `EimanW` account. PRs #11, #13, #14, #15, #27 and #28 were opened from the second account (`programmingeek`); their approvals came from M Huzaima, a friend outside the team, practising the reviewer side of the workflow.

## How this was produced

```sh
git fetch origin
git shortlog -sne origin/dev origin/main
git log origin/dev origin/main --no-merges --format=%ae | sort | uniq -c
git log origin/dev origin/main --no-merges --numstat --format='@%H|%ae'   # then drop the excluded paths, and sum by author and by path rule
gh pr list --state all --limit 50 --json number,title,author,mergedAt,headRefName
```

Counting with `git log --all` in a working clone also includes local-only branches, so those numbers differ between machines. This table uses only pushed refs so that a fresh clone gets the same figures. The totals grow as pull requests merge.

This refresh also resolves git's `{old => new}` and `old => new` rename notation in the `--numstat` output to the destination path before applying the exclusion and path rules, so renamed files land in the module and exclusion bucket they currently belong to. The previous snapshot did not do this, which slightly overstated the `EimanW` account's M14 commit count (15 instead of 13) and understated M10 lines; both are corrected here against the same history.

## Sign-off

The author confirms that the row above describes the contribution accurately.

| Author | Signature | Date |
| --- | --- | --- |
| Eiman Wasim | | |
