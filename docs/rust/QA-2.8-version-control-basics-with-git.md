# 2.8 Version Control Basics with Git (Cargo Fetches Dependencies from Git Hosts Too)

The ingest team's shared folder holds `batch.txt`, `batch_final.txt`, `batch_final_v2.txt` and `batch_FINAL_really.txt`. Someone overwrote someone else's edit, and nobody can say which file is current. The fix is a record of every state of the project, and that is what Git keeps. Rust makes Git matter more than usual, because Cargo, its build tool, creates a Git repository for every new project and can fetch dependencies straight from a Git repository, recording the exact commit it used.

This section teaches Git from first principles, in two pages. It is split because the first page explains what a commit is and the second builds on it with branching, sharing and Cargo, and the rules of this roadmap forbid compressing a long section.

## The two pages

| Page | The question | What it covers |
|---|---|---|
| [2.8.1](QA-2.8.1-git-commits-the-index-and-history.md) | "What does Git actually record?" | The working folder, the index and the repository; commits, trees and blobs as hash-named objects; why identical content shares one hash and one changed byte changes it; `git diff`; recovering an old version; `.gitignore` |
| [2.8.2](QA-2.8.2-git-branches-merging-remotes-and-cargo.md) | "How do several people work at once, and where does Cargo come in?" | Branches as movable pointers, merging and conflict markers, merge commits with two parents, remotes, a rejected push, `cargo new`'s repository, a Git dependency, `Cargo.lock` pinning a commit hash, `cargo update` and `rev` |

## How they connect

The first page ends with the fact that a commit is a snapshot named by a hash of its contents. The second page uses that fact three times: a branch is a label on one such hash, a merge joins two of them, and Cargo's lock file stores one as a dependency's identity.

```text
   commit hash  --names-->  one exact state of a project
        |
        +-- branch:  a label that moves along the chain
        +-- merge:   a commit with two parents
        +-- Cargo.lock:  "build against exactly this commit"
```

## What the pages assume

No Git knowledge. The commands are shown with their output and explained as they appear, and the experiments used a placeholder identity in scratch repositories. The Cargo parts are previews of Chapter 4 and later, and they use only enough of Cargo to show how it treats Git: the manifest line, the lock file entry, and the update command.

Section 2.9 closes the chapter with advice on how to use the rest of the roadmap: reading the compiler's errors.

## Sources

- [Pro Git, Chapter 1.3: What is Git?](https://git-scm.com/book/en/v2/Getting-Started-What-is-Git%3F): the snapshot model and the three states.
- [The Cargo Book, Specifying Dependencies](https://doc.rust-lang.org/cargo/reference/specifying-dependencies.html): Git dependencies.

The two pages carry their own sources and verification dates. The shared-folder story is a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
