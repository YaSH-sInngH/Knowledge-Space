# 3.8 Platform Tiers and the Target Tier Policy

The ingest team's architecture review has a line item: "Which platforms may we depend on?" The tech lead wants a rule that a new engineer can apply without asking. The draft says: Linux on x86-64 and ARM64 for production, macOS on Apple silicon for laptops, a static Linux build for containers, and WebAssembly for a demo. Someone then asks the awkward question. The Rust project lists over three hundred targets. If the team picks a target, how much of it will actually work, and who stands behind that?

[Section 2.6.5](QA-2.6-target-platforms-and-target-triples.md) gave the three tier definitions in two sentences each. This section reads the source of those definitions, the **target tier policy**, counts what is in each tier, and checks how the tiers line up with what `rustup` can install ([section 3.7](QA-3.7-targets-and-cross-compilation.md)). The tables were fetched on 2026-12-12 from the rustc book, and the counts are those of that day. The `rustup` list came from the scratch install of section 3.1, with `rustup` 1.29.3.

## 3.8.1 What each tier promises

The platform support page of the rustc book states the promises in short phrases. Tier 1: "guaranteed to work", because "automated testing ensures that each tier 1 target builds and passes tests after each change". Tier 2: "guaranteed to build", because "automated builds ensure that each tier 2 target can be used as build target after each change. Automated tests are not always run so it's not guaranteed to produce a working build, but tier 2 targets often work to quite a good degree". Tier 3: "the Rust codebase has support for, but which the Rust project does not build or test automatically, so they may or may not work. Official builds are not available."

The reasons for the words come from the target tier policy, which sets the requirements a target must meet to be in each tier. Reading them side by side shows what separates the tiers, and each requirement is a promise someone can be held to:

| | Tier 3 | Tier 2 | Tier 1 |
|---|---|---|---|
| The policy's own summary | "the Rust project provides no official support for a target" | "guarantees that a target builds, and will reject patches that fail to build" | "guarantees that a target builds and passes all tests, and will reject patches that fail to build or pass the testsuite" |
| People on record for the target | designated "target maintainers" | a team of "at least 2 developers" | "at least 3 developers" |
| Approval to enter | a compiler team member reviews the proposal | the compiler team, and the infrastructure team for its CI | the compiler and infrastructure teams, "typically ... via a full RFC" |
| Wider interest required | no such requirement in the part I read | must "have value to people other than its maintainers" | "substantial, widespread interest" and "multiple production users of Rust across multiple organizations or projects" |

The table is a summary of selected requirements, not the whole policy, which is long and has more conditions at each tier (documentation, licensing, build and test infrastructure). I read the opening requirements of each of the three tier sections, not every clause.

Three lessons follow from the text. First, the tiers are about **testing**, not popularity: the dividing line between tier 1 and tier 2 is whether the project runs the test suite for the target on every change. Second, each tier has people attached: a tier 1 target needs three maintainers on record, which is why the list is short. Third, targets move: the policy says a tier 1 target "may be demoted or removed if it becomes obsolete or no longer meets this requirement," and the page points to the project's Forge site for the procedures that promote and demote. A decision made on today's table should be revisited.

## 3.8.2 Reading the table, and "host tools"

The platform support page is organized in five tables, and the counts are a check on understanding. I parsed the tables from the page's HTML and counted the rows:

| Table | Targets |
|---|---:|
| Tier 1 with host tools | 7 |
| Tier 1 without host tools | 1 |
| Tier 2 with host tools | 27 |
| Tier 2 without host tools | 85 |
| Tier 3 | 212 |
| **Total** | **332** |

The total is 332, the number `rustc --print target-list` printed on 1.100.1 in section 2.6, so the page lists every built-in target exactly once.

"Host tools" is the phrase to understand. The page says that tier 1 targets with host tools "additionally support running tools like `rustc` and `cargo` natively on the target, and automated testing ensures that tests pass for the host tools as well. This allows the target to be used as a development platform, not just a compilation target." In plain terms, you can sit at a machine of that kind and build Rust there. The seven tier 1 targets with host tools are `aarch64-apple-darwin`, `aarch64-pc-windows-msvc`, `aarch64-unknown-linux-gnu`, `i686-unknown-linux-gnu`, `x86_64-pc-windows-gnu`, `x86_64-pc-windows-msvc` and `x86_64-unknown-linux-gnu`. The one tier 1 target without host tools is `i686-pc-windows-msvc`: the project guarantees programs for it build and pass tests, but does not promise that the compiler itself runs there. A target without host tools is something you compile for, from a different machine.

## 3.8.3 Tiers and what `rustup` offers

Section 3.7 found that `rustup target list` offered 119 targets, against 332 built in. The tier tables explain the gap, and I checked it by comparing the names. Every one of the 119 is in tier 1 or tier 2, none is in tier 3, and the only tier 1 or 2 target missing from the `rustup` list is `s390x-unknown-none-softfloat`:

```text
tier 1 + tier 2 targets on the page:   120
tier 3 targets on the page:            212
targets in `rustup target list`:       119
  in tier 1 or 2:                      119
  in tier 3:                             0
  tier 1/2 not in the list:              1
    (s390x-unknown-none-softfloat)
```

So for practical purposes, "installable with `rustup target add`" means "tier 1 or tier 2". The mechanism is stated in the tier 3 definition itself: "Official builds are not available." A tier 3 target has no prebuilt standard library to download, and the way to use one is the `build-std` route of section 3.7.3, with the caveats there. I did not investigate why the one tier 2 target is absent from the list.

One more note from the tier 2 text matters to anyone using `rustup doc`: "The `rust-docs` component is not usually built for tier 2 targets, so Rustup may install the documentation for a similar tier 1 target instead."

## 3.8.4 Applying it to the ingest service

Now the review's line item can be answered from the tables instead of guesses. I looked up each target the team named:

| Use | Target | Tier |
|---|---|---|
| x86-64 production, dynamic | `x86_64-unknown-linux-gnu` | 1, with host tools |
| ARM64 production, dynamic | `aarch64-unknown-linux-gnu` | 1, with host tools |
| Apple silicon laptops | `aarch64-apple-darwin` | 1, with host tools |
| x86-64 static container | `x86_64-unknown-linux-musl` | 2, with host tools |
| ARM64 static container | `aarch64-unknown-linux-musl` | 2, with host tools |
| Browser demo | `wasm32-unknown-unknown` | 2, without host tools |

The rule the lead can write down is straightforward. Tier 1 targets carry the project's test guarantee: the Rust project tests its own code, standard library and tools on them after every change. That says nothing about the team's code, which still needs the team's own tests, but it does mean a failure on those targets is unlikely to come from the toolchain. For the tier 2 targets, the project promises only that the build succeeds. The static container targets are the ones the team most wants, and the promise there is weaker than for the glibc builds: the tests for those targets are not always run by the project, so the team should run its own tests on the static build, in the environment where it will run. The static ARM64 binary in section 3.7 was built and not executed, which is exactly the gap this tier means: someone has to run the test suite on an ARM64 machine, or under emulation, before shipping it.

For a target in tier 3, the rule is to treat it as a project of its own: an owner who builds the standard library from source, pins the compiler version as section 3.7 advised, and accepts that the Rust project does not test it.

## 3.8.5 Try it yourself

1. Look up `riscv64gc-unknown-linux-gnu` and `thumbv7em-none-eabihf` on the platform support page. In which tables are they, and what does that tell you about running `rustc` on each?
2. Your CI builds `aarch64-unknown-linux-musl` and the tests pass on an x86-64 runner that only compiles it. What has been verified, and what has not?
3. A proposed target has one maintainer and is used by a single company. Which tier could it qualify for under the policy, and which could it not?
4. Why does the count 332 appear both in `rustc --print target-list` and on the platform support page?

**Solutions.**

1. `riscv64gc-unknown-linux-gnu` is in the tier 2 table with host tools, and `thumbv7em-none-eabihf` is in the tier 2 table without host tools. The first can run `rustc` and `cargo` natively; the second, a bare-metal microcontroller target, is only ever compiled for from another machine.
2. It shows that the code compiles and links for that target. It does not show that the program runs correctly on ARM64, because an x86-64 runner cannot execute those instructions, as the `Exec format error` showed. The project's tier 2 promise stops at "builds", so the first real test needs ARM64 hardware or emulation.
3. Tier 3 only, as far as the parts of the policy I read go. A tier 3 target needs designated maintainers on record, and I found no minimum number or wider-interest requirement in the opening requirements I read. Tier 2 requires at least two maintainers and value "to people other than its maintainers", and tier 1 requires three maintainers and "multiple production users ... across multiple organizations".
4. Because the page is meant to list every built-in target once. I summed its five tables, 7 + 1 + 27 + 85 + 212, and got 332, the same as the compiler's own list on 1.100.1. A future release could add or remove targets, so the two numbers can differ on another day.

## Closing thought

A tier is a promise with a price: someone has to run the tests and answer the bug reports. When the project promises "guaranteed to work", it means it ran the tests, and when it promises "guaranteed to build", it did not always: the page says tier 2 tests "are not always run". Pick a target with that difference in mind, and run your own tests where the project does not.

Next, making the whole team use the same toolchain: pinning with `rust-toolchain.toml`.

## Sources

- [The rustc book, Platform Support](https://doc.rust-lang.org/rustc/platform-support.html): the three tiers, the host-tools distinction, the tables of targets and tiers, and the note on `rust-docs` for tier 2.
- [The rustc book, Target Tier Policy](https://doc.rust-lang.org/rustc/target-tier-policy.html): the requirements for tiers 3, 2 and 1, including the numbers of maintainers and the demotion language.
- [The rustup book, Cross-compilation](https://rust-lang.github.io/rustup/cross-compilation.html): `rustup target list` and `rustup target add`, which the comparison used.

The counts and tier assignments were read from the pages as served on 2026-12-12 and will change over time. The comparison with `rustup target list` used `rustup` 1.29.3, and the check was done by a short script that compared the names; the 119, 120, 212 and 332 figures are its output. The quoted policy sentences are from the page text on that date, and the tier 1 documentation requirement in the table is my paraphrase, as noted in the text. The architecture review and its line item are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
