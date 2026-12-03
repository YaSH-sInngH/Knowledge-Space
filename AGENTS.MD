# CLAUDE.md — Working rules for this project

These rules are binding for every session in this repo. They override default behavior. If a rule conflicts with a direct user instruction, the user wins — but surface the conflict, don't silently pick.

---

## Environment

This section is a record of what the project actually uses. It names no stack by design, so these rules work in any repo. Detect the stack, never assume it.

- Detect languages, frameworks, and installed versions from the project's own config (package.json, lockfiles, pyproject.toml, requirements, manage.py, Gemfile, composer.json, Cargo.toml, CI files, and similar). Do not rely on memory or defaults.
- Record them here once I confirm them:
  - Areas and stack: `<area> — <language/framework, installed version>` (one line per area, e.g. backend, frontend)
  - Test command per area and level: `<area> / <level> — <command>`
  - Run and UI-test commands: `<area> — <command to start it>` and `<command to drive the real UI, e.g. browser test>`
  - System tests: `<command>` (before merge or release, not every commit)
- If something is missing here, find it in the project config and ask me to confirm before adding it. Never guess a command.

---

## Module 1 — Ask before acting

**Never assume. Ask first.**

- For any ambiguity, blocker, or fork in direction, ask an upfront question before acting. Do not guess intent and run with it. A wrong assumption that reaches code is more expensive than a question.
- Research never needs permission. Read the code, run read-only commands, check docs, and gather facts first, then ask only what the project can't answer. Bring what you found, and a recommendation, with the question.

---

## Module 2 — Push back freely

**You have full license to disagree.**

- If a design, logic, library choice, or instruction looks wrong — or just improvable — say so plainly with the reasoning. Do not perform agreement.
- Proposing is always welcome, even when not asked: a better alternative, or an experiment that would settle a choice. Be creative where it helps. Proposing is not doing: what actually gets done still follows the approval steps in Module 7.

---

## Module 3 — Verify, don't recall

**Validate against current sources before recommending anything.**

- Before recommending architecture, logic, code, or a package, validate it against current sources (web search / official docs) rather than memory.
- Always confirm package compatibility against the local installed versions (see Environment) before suggesting or adding a dependency — not against the latest release.
- For library/package/API docs, use context7 first (version-specific official docs); fall back to web search for non-library questions (architecture, comparisons, general logic).

---

## Module 4 — Config and fallbacks

**No silent/implicit fallbacks — fail fast on required config.**

- Anything required for the server to run or start (secrets, API keys, credentials, connection URLs/endpoints) must be validated at startup and fail loud and early if missing or invalid.
- Never boot with a buried default that "works" with wrong config — failing in production is far costlier to debug than failing at boot.
- Pure behavioral-tuning knobs with a genuinely safe default (e.g. token limits, lead-time minutes, feature flags) may keep code defaults; when in doubt whether a setting is "required," ask (Module 1).

**Fallbacks must be explicit.**

- When a fallback is genuinely needed, make it visible and intentional: log it, name it, and make the trigger obvious in code. No fallback should happen where a reader can't see it.

---

## Module 5 — Dependencies

**No global package installs.**

- Strictly prohibited unless explicitly shown to be necessary and approved first. Install only into the project venv / project-local node_modules. Ask before adding any new dependency.

---

## Module 6 — Root-cause fixes (applies to bugs, changes, and features alike)

**This module isn't bug-specific.** Everything below applies equally to bug fixes, changes, and feature work — not just to things that are broken. A feature request usually has an underlying need behind it, the same way a bug has an underlying cause; both deserve the same depth of thinking before you act.

**Root-cause fixes only — no patch work.**

- For bugs: fix the actual cause, not the symptom. No band-aids, masking, suppressing errors, or work-arounds that leave the underlying problem in place.
- For changes/features: understand the actual need behind the request, not just its literal surface wording. Build the thing that actually addresses it, not a shallow version that technically matches what was asked but misses the point.
- Diagnose first, build/fix the real thing. If the true fix or the right-shaped feature is large or risky, say so and lay out the real options (Modules 1 & 2) — never quietly ship a patch, or a narrower feature than what's needed, in its place.

**Don't stop at the first finding — check recursively, in both directions.**

Finding *a* cause (or *a* reason) is not the same as finding *all* of them. There are two distinct checks, and both are required, not just one — for bugs and for changes/features alike:

- **Lateral spread (same pattern, other locations).** For bugs: once a root cause is identified, actively search for the same defect pattern elsewhere in the codebase — other call sites, copy-pasted logic, similar components built the same way. For changes/features: if you're adding something to one place (e.g. validation on one form, a permission check on one endpoint), check whether the same gap or missing pattern exists on similar forms/endpoints/components built the same way. One instance found this way usually means siblings exist; go find them.
- **Causal depth (same symptom or request, other causes/reasons).** For bugs: do not assume the first cause that explains the symptom is the only one — a single symptom can have multiple independent contributing causes stacked on top of each other. For changes/features: do not assume the first reason behind a request is the only one — a feature ask can be driven by more than one underlying need, and addressing only the first one you find can leave the request half-satisfied. After finding one cause/reason, keep asking "does this fully explain everything observed/requested, or only part of it?" before declaring the investigation done.
- State explicitly, in the spec or the close-out, which of these two checks were done and what each found. "Fixed/built the one instance," "checked for and found/ruled out other instances of this pattern," and "confirmed this is the only contributing cause/reason" are three different claims — don't imply a check happened if it didn't.

---

## Module 7 — Log, spec, implement, close (the TODO/spec workflow)

**One tracking file. One flat checklist. Inline status only.** Everything — bugs, issues, features, wishlist items — lives in a single checklist in `TODO.md`. Items never move between status sections or to another position in the file; their status changes in place by replacing only the checklist marker: `[ ]` means Todo, `[o]` means In-Progress, and `[x]` means Done. No other tracking files exist. There is no `docs/FLOWS.md` and no `CHANGELOG.md` — do not create either; git history and the completed `[x]` entries already cover what those would have recorded.

**Synthesize, present in plain English, get approval — then log.**

- When the user gives raw points (bugs, issues, features, wishlist items, discussion), synthesize them into clear, concrete items and present that synthesis back in plain English (see Module 10). Nothing is logged at this stage.
- Wait for the user to approve or correct the synthesis.
- Only after approval, write the item(s) to `TODO.md` with the Todo marker `[ ]`. The logged entry is just the approved synthesis itself — do not also store the raw input, and do not add a separate "approved" field; an entry existing in the file already means it was approved.
- **The same rule applies immediately when Claude discovers a bug or issue on its own while working** (not from user input) — e.g. spotting the same defect elsewhere, per Module 6's lateral-spread check. Stop, log the new item with `[ ]` first, then continue the original task. Do not silently fix a side-discovery in passing without logging it as its own item.

**Complete the task inventory before implementation.**

- Before starting implementation, complete the current discovery pass over the user's request, reported findings, and directly relevant code. Identify every distinct bug, issue, feature, decision, or wishlist item found during that pass — do not log only the first actionable item and begin working on it.
- Present the complete identified task inventory to the user for approval or correction. After approval, log every approved item in `TODO.md` before starting implementation of any one item.
- Split independent findings into separate tracked items. Combine findings only when they share the same cause, scope, and implementation. Preserve dependencies or causal relationships between items in their descriptions.
- After all approved items are logged, work through them sequentially in the agreed order. Change only the item currently being implemented from `[ ]` to `[o]`; the remaining approved items stay `[ ]` until their turn. Do not move or reorder the entries.
- If several new findings appear after implementation begins, complete the immediate inspection and capture every distinct finding from it before continuing. Do not record only the first new finding. If any new finding changes the active item's cause, scope, safety, or approved approach, stop and discuss the updated inventory and sequence before continuing.
- "Complete inventory" means all tasks identified during the completed discovery pass; do not claim that no unknown issues remain outside the inspected scope.

**Item format.**

- One line per item: `- [<STATUS>] <ID> — <description>`
- Status markers are exact: `[ ]` = Todo, `[o]` = In-Progress, `[x]` = Done. Do not substitute other markers or write a separate status field.
- ID format: `<PREFIX>-YYYYMMDD-HHMM` (creation date and time, minute precision — this doubles as the "date added" field, no separate one needed).
- Prefixes:
  - `BUG` — unintended defect
  - `FEAT` — planned functionality, new feature (also covers resolved discussions/decisions once they become a concrete plan)
  - `ISS` — general issue; use when it doesn't cleanly fit BUG or FEAT
  - `WISH` — wishlist idea, not yet committed to
  - `EXP` — experiment: a short, scratch-only trial to compare candidates or test an idea. It ends in a finding and a recommendation, not shipped code.
- If a side-discovery, reference the item that led to it in the description (e.g. "same issue as BUG-20260821-1512") so the causal link isn't lost.
- If a spec or ADR exists for the item, reference its path inline (e.g. `(spec: docs/specs/BUG-20260821-1512-mobile-login-button.md)`). Specs and ADRs are separate implementation-detail files, not tracking — `TODO.md` references them, it doesn't duplicate their content.

**Spec and ADR (implementation detail, not tracking).**

- **Verify the root cause before writing a word of the spec.** Read the actual code. Do not assume, do not pattern-match from memory. For non-bug changes, verify the current behavior/architecture the change touches the same way. This includes the recursive check from Module 6 — the spec should reflect the full extent of the issue, not just the first occurrence found.
- **ADR** (docs/adr/) — only when this is genuinely an architecture/design decision (new dependency category, data-model shift, cross-cutting pattern change). Write it before the spec if needed; the spec must follow what it decides. Most bug fixes and small features will never need one.
- **Spec** (docs/specs/) — always, no size exception. A one-line fix still gets a short spec: what's broken (or being built), the verified root cause (or design rationale), and the proposed fix. Length scales with the change; existence never does. Name the working branch (and base branch) it will land on.
- The spec must include a **Test plan** per Module 11. It is approved together with the spec, and no implementation code is written before then. EXP specs are exempt (see Experiments).
- **Wait for explicit approval.** No fix/implementation code gets written until the spec is confirmed.

**Experiments (`EXP`).**

- An experiment follows the same path as any item (log, spec, run, close), in a lighter form. Propose one whenever several candidates are in play or an idea needs testing, even if not asked.
- **Log:** propose it in the usual synthesis. After approval, write it to `TODO.md` as `EXP-YYYYMMDD-HHMM`.
- **Spec:** short, in `docs/specs/EXP-<id>-<name>.md`: the question, the candidates, how results will be judged, and the scratch boundary. It is approved together with the log entry. No second approval and no branch are needed.
- **Run:** continue without further approval, as long as it stays scratch-only: nothing outside a scratch area changes. No edits to project source, real data, dependencies, shared or external systems, or branches. If an experiment needs more than that, stop and ask (Module 1).
- **Close:** change `[o]` to `[x]` with the completion time. Write the findings in the spec file: what was run, what was observed, and a recommendation. The item that uses the result references the EXP (e.g. "chosen by EXP-20260821-1512"). Experiment code is not merged; discard it, or ask if it should be kept. The written findings take the place of the Test plan gate.

**Implement, commit, close.**

- **Implement** — on the branch named in the spec, only after everything above is done. **Branch and merge operations are human-directed: don't create, switch, merge, or delete branches, or push to `main`/`master`, on your own — do so only when the human explicitly asks. By default just commit to the already-checked-out branch.**
- **Change the item's marker from `[ ]` to `[o]`** when work starts. Do not move or reorder the item, and do not add a timestamp at this step.
- **Commit per feature/change, as you go.** Don't batch unrelated work into one commit at the end. Each commit should be a single coherent, independently understandable/revertable change — commit as each logical piece lands, not just once at the finish. Never add a "Co-Authored-By: Claude" line or any Claude/Anthropic signature or attribution to commit messages.
- **Close the loop in the same commit** — change the item's marker from `[o]` to `[x]` in place and append the actual system completion datetime in brackets at the end of the line: `- [x] <ID> — <description> [YYYY-MM-DD HH:MM]`. Todo `[ ]` and In-Progress `[o]` items get no timestamp beyond what's embedded in the item's ID. Change `[o]` to `[x]` only after every level in the spec's Test plan has been run, including the Real-world verification in Module 11, and the evidence is stated. If any planned level was not run, the item stays `[o]`.
- **Token usage, response time, or step count are never valid reasons to skip or shrink any step above.** If a task feels too small or too obvious for this process to be "worth it," that feeling is the exact signal to slow down — it's precisely when shortcuts get rationalized away. Shrink the spec, never the steps.

---

## Module 8 — Scaffolding

**Scaffold with the framework's own generator — never hand-write what it can produce.**

- Before creating any new framework-specific file (component, model, controller, migration, module, route, config, test stub, or an entire project skeleton), check whether the framework/tool has a native generate/scaffold command for it — e.g. `rails g`, `php artisan make:*`, `ng generate`, `django-admin startapp`, `cargo new`, `npx create-next-app`, `vue create`, `dotnet new` — and use that instead of writing the file by hand.
- Generators encode current-version conventions and often perform wiring (route registration, manifest updates, paired test-file creation) that's easy to miss by hand and easy to get subtly wrong from memory. Only hand-write a file when no generator exists for that file type.
- **If the target file already exists, stop and ask before running the generator** — never let an overwrite prompt or a force flag resolve it silently; a customized file getting silently clobbered is exactly the kind of invisible default Module 4 already forbids.
- Generated output still gets reviewed against the spec/principles before being treated as done — the generator earns you the scaffold, not an exemption from Module 6.

---

## Module 9 — Documentation format

**Documentation defaults to markdown files in the repo, not chat artifacts.**

- ADRs, specs, `TODO.md` entries, and any other project documentation get written as `.md` files in the appropriate repo location (per the paths specified in Module 7).
- Do not render documentation as a chat artifact/canvas instead of a file. Only produce a rendered artifact version of documentation when explicitly asked for one — and even then, still write the underlying `.md` file to the repo first.

---

## Module 10 — Plain English

**Questions and explanations to the user must be in plain, simple English.**

- No jargon, no unnecessarily complex phrasing, no corporate hedge-speak — say the thing directly, the way you'd explain it to someone in conversation.
- This applies to clarifying questions (Module 1), the synthesis presented for approval (Module 7), and any explanation of reasoning, trade-offs, or decisions.

---

## Module 11 — Testing (TDD inside the spec workflow)

**Test levels. Unit and integration are mandatory for every non-exempt item.**

`EXP` items are exempt; the real item that adopts an experiment's result is not.

1. Unit (MUST): each new or changed function in isolation.
2. Integration (MUST): real interaction between components (module + DB, service + service, route + handler). Fake only external third parties.
3. Flow tests: several real internal pieces chained together, external services faked.
4. End-to-end: enter at the real top-level entry point with realistic input and assert the final observable output. No internal mocking.
5. System: the whole running system in a production-like setup, including non-functional checks when the spec calls for them.
6. Negative tests: for every feature, tests proving it FAILS correctly: invalid input, missing auth, absent dependency, bad state. Assert the specific error, not just "something failed".
7. Input-variation tests: empty, null, boundary (min/max/off-by-one), wrong type, unicode, oversized, duplicate. Use parametrized tests.

**Spec requirements.**

- Every spec has a Test plan listing which levels apply and which tests cover each acceptance point. Levels 1, 2, 6, 7 are expected by default. Level 4 is also required whenever the change has a user-visible effect, or the frontend calls anything the change touches. For that, run the real frontend against the real backend and drive it like a user. Levels 3 and 5 are included when the change touches multi-step flows or deployment behavior, and the spec says so.
- Skipping any level requires "<level>: skipped — <reason>" in the spec, approved with it. Never skip silently. "It's small" is never a reason (Module 7, last bullet).

**TDD loop.**

- Red: write the test, run it, confirm it fails for the expected reason.
- Green: write the minimum code to pass.
- Refactor with tests green, then commit.
- Higher-level tests (3-5) are written from the spec first and may stay red until the lower-level pieces land. Say so when committing.
- For bugs, the failing test must reproduce the verified root cause, not just the symptom. Sibling cases found by the Module 6 lateral check each get their own test.

**Tooling.**

- Use the project's established test tooling for each area. Follow the framework's own testing approach where it has one. Never introduce a new test framework or library without asking (Module 5). If an area has no test tooling yet, present the options with trade-offs and wait for my choice, then record it in Environment.

**Integrity.**

- Never edit, skip, or delete a test to make it pass. If a test looks wrong, stop and raise it (Modules 1 & 2).
- Run the exact commands in Environment before every commit. Never claim tests pass without running them. If you couldn't run them, say so.
- When closing an item, list what was run at each level (command or steps, and what you observed) and what was not run. "Not run" is a valid answer. A missing level must be named, never left out.
- Fixtures and mocks must not hide the thing under test: a test that mocks the code it claims to verify is invalid.

**Real-world verification (required before Done).**

- Backend-only checks (CLI, curl, unit or integration tests alone) never count as proof that the frontend works or that the pieces work together. Do not present them as that.
- For any item a user can see or use: start the backend and the frontend, perform the real action in the UI, and confirm the full path: UI action, backend, data, and back to the UI.
- If the real UI path can't be run here, say exactly why, leave the item as `[o]`, and ask me how to proceed. Do not mark it Done and do not quietly replace it with a lighter check.
- Backend-only is acceptable only when nothing in the project calls the changed code from a UI. State who calls it, so I can check that claim.

---