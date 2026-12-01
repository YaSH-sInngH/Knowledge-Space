# Python section numbering and filenames

The user approved the naming proposal with “go ahead.” Working branch: `main` (already checked out). Base branch: `main`.

## Findings and approved scope

Gen AI content uses section files such as `p2c3.3-linear-regression.md`, with chapter.section numbers in its TOC. Backend uses the `p1` prefix. The approved Python prefix is `p3`.

Lateral check: inspected Gen AI filenames, headings, and README links, plus the Python TOC. Python has only a README, with unnumbered topic bullets and three orientation headings labeled as fractional chapters. Causal check: matching the existing organization requires both visible section identifiers and a documented filename convention, rather than simply changing chapter titles.

- Retain Chapters 1–55 and their existing titles and order.
- Consolidate orientation into Chapter 0, with sections 0.1–0.3 and numbered nested topics.
- Number each subsequent chapter's topic bullets as chapter.section, starting each chapter at section 1.
- Document one file per section as `p3c<chapter>.<section>-<lowercase-hyphenated-title>.md`, with nested topics normally inside the parent section file.
- Preserve all topic wording, depth guidelines, and existing links. Add content links only when files exist; this task creates no lesson files.

## Test plan

- Unit, integration, flow, system, and application UI tests: skipped — this change only numbers and organizes Markdown; no executable functions, components, or application UI change.
- Document verification: compare topic text/order against the committed README, check continuous unique numbering and preserved Chapters 1–55, and verify orientation nesting.
- Negative/input variation: reject duplicate or skipped section IDs, unnumbered chapter bullets, missing local files, and missing heading anchors.
- Review the diff and run `git diff --check`; confirm no files outside the approved TOC and workflow records are staged.

## Validation

- Ran a Python standard-library document check: all original topic text is preserved verbatim and in order against `git show HEAD:docs/python/README.md`.
- Confirmed 56 chapters numbered 0–55, 463 sections, and 20 nested orientation topics. All section/topic IDs are unique and sequential; orientation contains sections 0.1–0.3 with 4, 7, and 9 nested topics respectively.
- All 29 local Markdown links resolve, heading anchors are unique, and the Python directory still contains only README.md. No lesson placeholders or links to future files were added.
- Reviewed the diff, including orientation nesting, filename examples, and unchanged language/engineering depth rules. Ran `git diff --check` successfully.
- Executable/application tests were not run for the Markdown-only reasons in the test plan. The root README edit and untracked AGENTS.MD remain outside this change.
