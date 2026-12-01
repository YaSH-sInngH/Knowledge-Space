# Correct Python filename part prefixes

The user clarified that `p` identifies a TOC part, not a subject. The earlier interpretation was incorrect. Working branch and base branch: `main` (already checked out).

## Verified cause and scope

All 116 existing Python lessons belong to Part 1 but use the `p3c` prefix. The README naming guide explicitly describes the same mistaken subject-based interpretation, and TOC and previous/next links reference those filenames.

Lateral check: reviewed existing Python filenames, the naming guide, and the TOC/navigation references. Causal check: renaming files alone would leave broken links and a guide that recreates the mistake; all three need correction. Earlier specs record the prior decision and are historical; this correction supersedes their prefix interpretation.

- Rename all existing Part 1 lessons from `p3c...` to `p1c...` without changing chapter numbers, section numbers, or lesson content.
- Update TOC and previous/next links to the new filenames.
- Document `p<part>c<chapter>.<section>-<title>.md`, with examples for Part 0, Part 1, and Part 2.
- Leave other subjects and the user's unrelated working changes untouched.

## Verification plan

- Compare every renamed file with its committed original, allowing only the link-prefix substitution; confirm code examples are byte-for-byte unchanged.
- Verify exactly 116 lesson files and one-to-one TOC coverage, all local files/anchors, previous/next navigation, and the absence of stale p3c references in current Python documents.
- Run `git diff --check` and review staged rename detection and file scope.
- Unit, integration, flow, application UI, and system tests: skipped — this is a Markdown filename/link correction with unchanged executable examples and no application UI. Document link traversal and unchanged-example comparison verify the affected behavior.
- Negative checks: reject existing rename destinations, missing links, unexpected file counts, or changes to code examples.

## Validation

- Compared all 116 renamed lessons with `git show HEAD:docs/python/<old-name>`: only `p3c` → `p1c` link substitutions differ, and every fenced code example is byte-for-byte unchanged.
- Verified 116 Part 1 files and one-to-one TOC coverage, all 491 local links and heading anchors, and complete previous/next navigation. No p3c filenames or references remain in current Python documents.
- Confirmed the guide describes TOC part prefixes and gives p0, p1, and p2 examples. No destination collisions occurred.
- `git diff --check` passed. Executable examples were not rerun because their contents are unchanged; the affected document navigation was checked directly.
