---
name: sectile-lite-rewrite-story
description: "Reformat a ticket's raw description and optional comments into structured GitHub-Flavored Markdown (User Story, Context, Acceptance Criteria, Notes)."
---
# Rewrite Story

Standalone utility: preserves stage, status, priority, and assignee.

## Shared Contracts
Load before executing:
- `sectile-lite contract tracker`
- `sectile-lite contract session`

Read customisations (`<workspace>/.sectile-lite/rewrite-story.md`, `~/.config/sectile-lite/rewrite-story.md`). Support `customize` / `customize team`.

## Goal
Transform an unstructured ticket description (optionally incorporating comment decisions) into a clean GitHub-Flavored Markdown story, preview it for user approval, and update the ticket description only when confirmed.

## Read first
- `sectile-lite get <key> --cwd "."`.

## Steps
1. **Inspect ticket**: read title, current description, and comments via `sectile-lite get <key>`.
2. **Draft structured GFM**:
   - **User Story**: `As a <role>, I want <capability>, so that <benefit>.`
   - **Context**: Problem background and technical constraints from the ticket/comments.
   - **Acceptance Criteria**: Verifiable `- [ ]` checklist items grounded strictly in the ticket and comments.
   - **Notes**: Open risks, references, or decisions surfaced in comments.
3. **Preview & confirm**: show the full formatted Markdown to the user. Apply it via `sectile-lite update-description <key> --body-file <tmp>` **only after explicit user confirmation** (or if the user explicitly asked for direct write upfront).

## Do not
- Do not change stage labels, status, priority, assignee, or branches.
- Do not delete or rewrite existing comments.
- Do not invent requirements absent from the ticket or comments.

## Report
- Formatted GFM preview.
- Summary of comment points incorporated.
- Whether `sectile-lite update-description` was applied or awaits confirmation.
- End with the mandatory `### 📋 Status Update` block.
