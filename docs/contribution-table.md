# Contribution table

Generated from the Git history of the integration branches. Nothing here is estimated: every number comes from the commands in [How this was produced](#how-this-was-produced). Team members should check their own row and sign at the end.

**Snapshot:** `origin/dev` at `2a98ba3` and `origin/main` at `d95100b`, taken 6 December 2026 after pull requests #20 to #23 and #26 merged and before this document's own commit. `main` is an ancestor of `dev`. Pull requests still open (#24, #25, #27) and the closed demo PR #19 are not counted.

## Summary

| Member | Modules owned | Key pull requests (merged) | Commits | Lines changed |
| --- | --- | --- | ---: | ---: |
| Eiman Wasim (`i243081@isb.nu.edu.pk`, GitHub `EimanW`) | M1, M2, M3, M7, M8, M9, M10, M11, M12, M13 | #1 verdict engine and shared schemas, #2 profile store, #3 gateway API, #4 web UI, #5 to #10 fake-mode, answer-resume, discover-stream and what-if fixes, #12 M10 QLoRA scorer, #16 orchestration layer, #17 M10 test-label review, #18 evidence calibration and verdict tuning, #20 scorer image hardening, #21 feasibility overlap fix, #22 ADR numbering, #23 README quickstart, #26 tuned verdict floor | 85 non-merge (110 with 25 merge commits) | +75,017 / -4,824 |
| Sulaim (`138214021+programmingeek@users.noreply.github.com`, GitHub `programmingeek`) | M4, M5, M6 and M6i, M14 | #11 starter platform (M14), #13 tools and scouts (M5, M4), #14 knowledge base, ingestion and retrieval evaluation (M6, M6i), #15 CI npm install-scripts fix | 23 non-merge (24 with 1 merge commit) | +10,879 / -102 |

`git shortlog -sne origin/dev origin/main` reports 110 commits for Eiman Wasim and 24 for programmingeek. Those totals include merge commits, which carry no lines. The table above lists non-merge commits so that every counted commit has a diff.

## Commits and lines by module

A commit is counted once per module it touches, so module rows add up to more than the totals. Files are assigned to modules by the path rules below. Lines are added / deleted, counted with `git log --numstat` over non-merge commits, and include generated and data files, so large numbers do not always mean hand-written code (for example captured evaluation results under `eval/results/` count toward M13).

| Module | Eiman commits | Eiman lines | Sulaim commits | Sulaim lines |
| --- | ---: | ---: | ---: | ---: |
| M1 Gateway and UI | 13 | +10,161 / -255 | 3 | +131 / -22 |
| M2 Profile DB and cache | 11 | +2,401 / -130 | 0 | +0 / -0 |
| M3 Orchestrator | 13 | +1,426 / -65 | 0 | +0 / -0 |
| M4 Scouts | 2 | +50 / -7 | 2 | +754 / -0 |
| M5 Tool layer | 1 | +0 / -0 | 3 | +1,519 / -0 |
| M6 and M6i KB and ingestion | 2 | +1 / -1 | 13 | +6,247 / -56 |
| M7 Niche analyst | 7 | +281 / -23 | 0 | +0 / -0 |
| M8 Idea debate | 4 | +136 / -3 | 0 | +0 / -0 |
| M9 Validators | 14 | +857 / -47 | 0 | +0 / -0 |
| M10 Fine-tuned scorer | 34 | +31,649 / -1,439 | 0 | +0 / -0 |
| M11 Verdict engine | 4 | +1,036 / -3 | 1 | +22 / -5 |
| M12 Critic and guardrails | 4 | +139 / -5 | 0 | +0 / -0 |
| M13 AgenticOps and eval | 22 | +21,885 / -522 | 0 | +0 / -0 |
| M14 Platform and delivery | 15 | +770 / -22 | 8 | +1,519 / -19 |
| Shared schemas | 2 | +181 / -0 | 2 | +266 / -0 |
| Docs and other | 39 | +4,044 / -2,302 | 9 | +421 / -0 |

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

- Commits are attributed by the Git author identity, which is the only authorship the history records. Some work under the Eiman Wasim identity was prepared with AI coding tools. Those tools and what they did are listed in [docs/ai-usage-log.md](ai-usage-log.md).
- Eiman's commits in M4, M5 and M6 are the initial repository layout (empty `.gitkeep` placeholders, commit `a0c454c`), for M4 one change to the scouts client, endpoint and a test made while integrating metrics and live scoring (commit `9b22b0a`), and for M6 a one-line link fix in `docs/knowledge-base.md` made when the ADRs were renumbered (pull request #22).
- The M10 lines include the two committed Trivy reports under `services/scorer/security/` (pull request #20), about 25,000 lines of generated JSON.
- PR author is the GitHub account that opened the pull request, from `gh pr list`. PRs #1 to #10, #12, #16, #17, #18, #20 to #23 and #26 were opened by `EimanW`. PRs #11, #13, #14 and #15 were opened by `programmingeek`.

## How this was produced

```sh
git fetch origin
git shortlog -sne origin/dev origin/main
git log origin/dev origin/main --no-merges --format=%ae | sort | uniq -c
git log origin/dev origin/main --no-merges --numstat --format='@%H|%ae'   # then sum by author and by path rule
gh pr list --state all --limit 50 --json number,title,author,mergedAt,headRefName
```

Counting with `git log --all` in a working clone also includes local-only branches, so those numbers differ between machines. This table uses only pushed refs so that any team member gets the same figures from a fresh clone. The totals grow as pull requests merge.

## Sign-off

Each member confirms that the row above describes their contribution accurately.

| Member | Signature | Date |
| --- | --- | --- |
| Eiman Wasim | | |
| Sulaim | | |
