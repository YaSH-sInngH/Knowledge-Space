# Part 2: Intermediate Python

The user requested Part 2 after establishing the content-depth policy and correcting the filename prefix to the TOC part number. Working branch and base branch: `main` (already checked out).

## Scope and discovery

Write a section file for each existing topic in Chapters 15–27, using `p2c<chapter>.<section>-<slug>.md`, and link the existing numbered entries. Preserve other parts and existing Part 1 lessons.

Lateral check: read every Part 2 section and checked the existing Part 1 format and corrected naming guide. Causal check: the scope includes concepts, usable examples, navigation, version differences, and verifying real boundary behavior; it is not only replacing TOC labels with files.

- Language, object design, generator/decorator/context protocols, static typing concepts, dependency workflows, testing strategy, and database/HTTP engineering receive explanations, practical examples, pitfalls, and practice.
- Standard-library groups and third-party tools remain concise: use cases, major capabilities, limitations, and official sources rather than API tutorials.
- Identify newer syntax, static-checking demonstrations, package-specific examples, and commands requiring a prepared project. Do not install packages or contact public APIs/databases merely to run a lesson.

## Sources and environment

Use official Python 3.15 documentation, typing specification, PyPA specifications, and the tool vendors' documentation. Context7 is unavailable. Installed CPython versions used for checks are 3.13.11 and 3.14.0; no 3.15 interpreter is installed. The selected 3.13 environment already includes pytest 9.0.2, hypothesis 6.165.7, mypy 2.1.0, requests 2.34.2, httpx 0.28.1, and SQLAlchemy 2.0.51. Package examples, where included, must be checked only against verified available versions. No new dependencies or global installs.

## Verification plan

- Unit/example checks: run self-contained examples in isolated temporary directories; compare deterministic output and check intentional exception types.
- Integration: exercise real SQLite transactions/constraints and local file examples; run the embedded unittest/pytest examples and property-based checks with the already installed tools. Any network integration uses a controlled local server, never a production endpoint.
- Flow/end-to-end: verify one-to-one TOC coverage and previous/next navigation, all local links/anchors and valid Markdown, and run representative commands through their documented entry points. These are Markdown lessons, not a frontend/backend application.
- Negative/input variation: check invalid types, invariant violations, iterator exhaustion, exception cleanup, empty data, Unicode, SQL parameterization, and transaction rollback where relevant. Run an intentionally wrong implementation to confirm the testing lesson detects it.
- Type-checker checks: use the installed mypy for selected positive/negative contracts, distinguish these checks from runtime execution, and state tools or features not tested.
- System tests: skipped — no production service, deployment, or application configuration changes. Live external services, unavailable-version examples, IDE-only actions, and absent optional tools are documented as not run.
- Fetch official reference pages and check fragments, review the diff, and run `git diff --check`. Keep validation scripts and scratch artifacts in a temporary directory.

## Validation

- Wrote and linked all 118 sections in Chapters 15–27 as `p2c...md` files, with approximately 25,000 words including examples and navigation. Language/engineering lessons include worked behavior, limitations, and practice; library/tool groups remain concise.
- `python3 /tmp/artofengineer-python-part2/validate.py` on CPython 3.13.11 passed: 102 executed standalone examples (101 deterministic output comparisons plus one environment inspection), three unittest suites, pytest and Hypothesis suites, two positive/negative mypy contract pairs, isolated venv creation, a real local HTTP CLI flow, and six HTTP negative cases.
- `PYENV_VERSION=3.14.0 python3 /tmp/artofengineer-python-part2/validate.py` passed: 101 standalone examples (100 output comparisons plus environment inspection), the same three unittest suites, venv and HTTP checks, and the 3.14 annotationlib example. Package-dependent examples/suites and mypy were unavailable in that interpreter and were checked in the existing 3.13 environment instead.
- The embedded TDD exercise failed with its explicit red stub, passed with the completed implementation, and failed again after a deliberate wrong-result mutation. The test-design suite covers eleven subcases for valid counts, boundaries, invalid ranges, None, strings, floats, and booleans. The property-based suite uses a bounded strategy and the existing Hypothesis installation.
- Real SQLite examples passed for statements/constraints, literal handling of SQL-like input, transaction rollback after a later constraint failure, and SQLAlchemy's local SQLite transaction. Context-manager examples verified cleanup while propagating failures. No external database or public API was contacted.
- HTTP integration ran the documented client through its command-line entry point against the documented local server on an ephemeral port. A second controlled server exercised error status, malformed JSON, negative and boolean counts, wrong response shape, and an oversized body, asserting the intended exceptions/messages.
- `python3 /tmp/artofengineer-python-part2/check_documents.py` passed: all 118 section IDs, original labels/order, p2 filenames, and previous/next links match; all 959 local links resolve; Markdown structure is valid. Part 1 files and TOC content outside Part 2 are unchanged.
- `python3 /tmp/artofengineer-python-part2/check_references.py` fetched 77 official reference pages and reported zero unresolved pages/anchors after correcting two anchors and replacing a documentation host that blocked automated access with its official source repository.
- Not run: Python 3.15-only sentinel/TypeForm blocks; pyright; absent optional tools such as Ruff, Black, pre-commit, pipx, coverage.py, Beautiful Soup, Alembic, and external database drivers; prepared-project dependency mutation commands or hosted CI/deployments. Their prerequisites and scope are stated in the lessons. No dependency was installed. System tests do not apply to this Markdown-only project change.
- Reviewed representative broad lessons, static-typing examples, testing suites, HTTP integration, transactions, and concise tool introductions. `git diff --check` passed; validation and example-created files remain in temporary directories.
