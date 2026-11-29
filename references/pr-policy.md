# Pull Request Policy & Safe Git Push Contract

Read `prCreationStage` and `pushStageCommits` from `sectile-lite config show` (and check repository `AGENTS.md` / `CLAUDE.md` overrides).

## `prCreationStage` Behaviour

- **`clarified`**: After the final clarification round (owner confirmed or zero open questions in unattended mode) and committing the report, push the task branch (`git push -u origin <branch>`), reuse an existing PR/MR or create a **draft** PR/MR, and link it via `sectile-lite link-pr <key> <url>`. Keep it draft until `adjust-issue`. If clarification artefacts are git-ignored, defer PR creation to `implemented`.
- **`specified`**: After writing and validating the specification, commit and push the task branch, reuse or create a **draft** PR/MR, and link it via `sectile-lite link-pr <key> <url>`. If specification artefacts are git-ignored, defer PR creation to `implemented`.
- **`implemented`** (default): Create or reuse the draft PR/MR only after implementation builds, linters, and tests pass.

Preserve an existing ready-for-review PR (never downgrade a ready PR back to draft). Lookup failure is never proof of absence: report the failure rather than creating duplicate PRs.

## `pushStageCommits` Behaviour

When `pushStageCommits` is `true`, push stage commits after each committed stage using a plain push (`git push -u origin <branch>` on first push, `git push origin <branch>` thereafter). Never push ignored artefacts or force-push.

## Safe Push Algorithm

1. Run `git fetch origin`.
2. If `origin/<branch>` does not exist: `git push -u origin <branch>` (never force).
3. If `git merge-base --is-ancestor origin/<branch> HEAD` succeeds: plain `git push origin <branch>`.
4. Only after an authorized local rebase rewrote published history: `git push --force-with-lease origin <branch>`.
5. If rejected due to remote updates: `git fetch origin`, `git rebase origin/<branch>` (or merge if safer), re-run checks if remote commits entered, and retry once.
6. Never run unguarded `git push --force`. Never merge, approve, or delete remote branches.
