# Part 1: Python Basics content

The user asked to start Part 1 after approving the TOC, depth policy, and section naming. Working branch and base branch: `main` (already checked out). No branch operations or new dependencies are needed.

## Scope and rationale

Write one lesson for each existing section in Chapters 1–14, using `p3c<chapter>.<section>-<slug>.md`, and link the exact existing section labels from README.md. Preserve the remaining TOC and approved numbering.

Language lessons explain behavior with practical examples, results, pitfalls, and practice. Broad sections need multiple worked examples. Standard-library introductions remain concise and link to official documentation. Mark newer features explicitly, distinguish executable examples from interactive instructions and multi-file demonstrations, and provide navigation between lessons.

Lateral check: inspected all Part 1 sections and the Gen AI file convention; no Python content files exist yet. Causal check: usable lessons require both explanations and tested examples, including imports across files, encodings, expected failures, and version boundaries. The scope includes those concerns rather than only expanding TOC bullets.

## Sources and environment

Consult official Python 3.15 tutorial, language reference, built-in and library documentation, and relevant PEPs. Context7 is not available. Locally installed interpreters include CPython 3.13.11 and 3.14.0; no 3.15 interpreter was found. Run suitable examples on installed versions; mark any 3.15-only examples as documentation-checked but not runtime-verified unless an existing interpreter becomes available. Do not install dependencies or change system interpreters.

## Verification plan

- Unit/example checks: execute independent code examples in isolated temporary directories and compare documented deterministic output. Verify illustrated errors by type rather than unstable full traceback text.
- Integration: execute multi-file module/package examples and file-format examples with real files in temporary directories; run the introductory unittest example through its CLI.
- Flow/end-to-end: follow TOC and previous/next links, verify complete one-to-one section coverage, and run representative lesson commands as a reader would. This is source documentation with no frontend/backend application.
- Negative/input variation: include and execute invalid input, empty values, boundary values, aliasing and Unicode examples where relevant. Clearly identify interactive, debugger, environment-dependent, and unavailable-version checks rather than claiming they ran.
- System tests: skipped — no application or deployment changes.
- Review lesson content and link integrity, check filenames/section IDs and Markdown fences, and run `git diff --check`.
- Store the validation evidence and any unrun checks here before closing the TODO item. No new test framework or package is introduced; validation scripts may live in a temporary directory.

## Validation

- Wrote all 116 section lessons (Chapters 1–14), approximately 25,000 words including examples/navigation, and linked the original numbered TOC entries. Each lesson contains practice and official references. Language sections use worked examples; library introductions stay focused on use cases and limitations.
- `PYENV_VERSION=3.14.0 python3 /tmp/artofengineer-python-part1/validate.py`: passed 193 executed examples/output comparisons, eight real multi-file integration commands, one negative package-invocation check, a unittest red/green demonstration, simulated input, and a real scratch-process pdb session. Thirteen file-labeled code blocks were exercised through their corresponding integration commands.
- `python3 /tmp/artofengineer-python-part1/validate.py` on CPython 3.13.11: passed the corresponding 191 output comparisons and the same integration/input/debugger checks. Two t-string blocks require 3.14 and were excluded on 3.13.
- The introductory test suite covers three normal/boundary inputs and two invalid inputs. Intentionally substituting addition for multiplication made the suite fail; restoring multiplication made it pass. Other examples exercise invalid conversions, Unicode decoding failures, aliasing, empty collections, duplicate arguments, and deliberate exception paths.
- `python3 /tmp/artofengineer-python-part1/check_documents.py`: all 116 filenames, section IDs, topic order, and labels match the approved TOC. All 491 local links resolve; previous/next links, headings, and fences are valid. Orientation and Parts 2–7 remain unchanged.
- `python3 /tmp/artofengineer-python-part1/check_references.py`: fetched 45 official documentation/PEP pages and checked linked fragments. Corrected combined fragment URLs during review and replaced the outdated dictionary anchor with the verified `dict` anchor; the final run reported zero unresolved pages or anchors. Explicit 3.15-only syntax and behavior were checked against the official documents.
- Not run: three Python 3.15-only code blocks (no installed 3.15 interpreter), interactive `help()` pager, IDE UI walkthrough, or live process attachment. These limitations are stated in the lessons and Part 1 introduction. T-string blocks were run on 3.14.0. No frontend/backend application exists for these Markdown documents, and no system/deployment tests apply.
- Read representative broad language lessons, concise library lessons, multi-file demonstrations, and the final TOC; ran `git diff --check` successfully. Validation scripts and all example-created files live in temporary directories, with no dependencies or global installation changes.
