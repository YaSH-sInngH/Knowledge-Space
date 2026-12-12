# 2.8.2 Git, Part Two: Branches, Merging, Remotes, and Cargo

[Section 2.8.1](QA-2.8.1-git-commits-the-index-and-history.md) gave the team a record of its changes. Now two developers want to work on the same file at the same time. One wants line 1 of `batch.txt` to name `y.example`, the other wants `z.example`. They should not have to take turns, and neither should be able to overwrite the other without noticing. Git's tools for this are branches and merges. After that, the team wants to share its repository with the rest of the company, which needs remotes, and one of its library crates is going to be pulled into another project straight from Git, which is where Cargo comes in.

This page follows those three steps. The Git outputs came from Git 2.43.0 in scratch repositories with a placeholder identity, and the Cargo outputs from Cargo 1.100.1 running with its home directory and toolchain in a scratch location.

## 2.8.2.1 A branch is a movable label

The history from the last page is a chain of commits. A **branch** is a name attached to one commit in that chain. The Pro Git book defines it exactly this way: "a branch in Git is simply a lightweight movable pointer to one of these commits," and when you commit "the branch pointer moves forward automatically". There is nothing heavy to create: making a branch writes a label, and no files are copied.

I made a branch called `fix-host` from the commit `cf8acbb`, switched to it, and committed the `z` change. Then I switched back to `main` and committed the `y` change. `git log --graph` draws what resulted:

```text
$ git log --oneline --all --graph
* b1e3bee Use z host
| * 16e175f Use y host
|/
* cf8acbb Add copy
* 63e3856 Add body line
* c065459 Add first batch
```

Read it from the bottom. Three commits are shared, then history forks into two lines of work. `b1e3bee`, on `fix-host`, and `16e175f`, on `main`, both have `cf8acbb` as their parent. Neither developer touched the other's commit, and neither lost anything. The work is parallel.

## 2.8.2.2 Merging, and what a conflict is

Parallel lines of work are useful once they come back together. `git merge fix-host`, run on `main`, asks Git to combine the two. Git's method is to find the commit where the two lines split, here `cf8acbb`, and compare each side with it. If the sides changed different parts of the file, Git applies both changes automatically. If both changed the same lines, it cannot know which to keep. Our two developers changed the same line, so:

```text
$ git merge fix-host
Auto-merging batch.txt
CONFLICT (content): Merge conflict in batch.txt
Automatic merge failed; fix conflicts and then commit the result.
```

The merge stops and `git status --short` shows `UU batch.txt`, "unmerged on both sides". Git has written both versions into the file with markers around them:

```text
<<<<<<< HEAD
host: y.example
=======
host: z.example
>>>>>>> fix-host
body 1
```

The Pro Git book explains the markers: "the version in HEAD ... is the top part of that block (everything above the `=======`), while the version in your [other] branch looks like everything in the bottom part". The line `body 1` is outside the markers because neither side touched it. To resolve the conflict, a person decides. The team agrees on `y.example`, edits the file to contain exactly the lines they want and no markers, then stages and commits:

```text
host: y.example
body 1
```

```text
$ git add batch.txt
$ git commit -m "Merge fix-host, keep y"
$ git log --oneline --graph --all
*   f649a05 Merge fix-host, keep y
|\
| * b1e3bee Use z host
* | 16e175f Use y host
|/
* cf8acbb Add copy
...
```

The new commit has two parents. I printed it:

```text
$ git cat-file -p f649a05
tree d504a68a64e06889c12df4fe588564422fae3c42
parent 16e175faf923c49eab1cd57ec8693f62ad904231
parent b1e3bee7f70b3cc6aecf4e31aaef3c76af79e0a6
author Test <test@example.invalid> <time>
committer Test <test@example.invalid> <time>

Merge fix-host, keep y
```

Two `parent` lines: a merge commit is the one commit in the chain that joins two lines. A conflict is not an error in Git or in the developers' work. It is Git reporting that two people made incompatible decisions and a person has to make a third.

## 2.8.2.3 Sharing: remotes

So far everything lives in one folder. A **remote** is another copy of the repository that people can fetch from and send commits to; GitHub and similar services host such copies. To try this safely, I made a bare repository, one that holds the history and no working folder, the kind of repository a shared server holds, and cloned it twice as two developers:

```text
$ git init --bare bare.git
$ git clone bare.git clone1
$ git clone bare.git clone2
```

`git clone` copies the whole history and sets up a remote named `origin` that points back at the source. `git push origin main` sends local commits to it. Developer 1 appended `extra 1` to `batch.txt`, committed and pushed. Developer 2, who had not fetched anything since cloning, appended `extra 2`, committed, and pushed:

```text
$ git push origin main
 ! [rejected]        main -> main (fetch first)
error: failed to push some refs to 'bare.git'
hint: Updates were rejected because the remote contains work that you do not
hint: have locally. This is usually caused by another repository pushing to
hint: the same ref. If you want to integrate the remote changes, use
hint: 'git pull' before pushing again.
hint: See the 'Note about fast-forwards' in 'git push --help' for details.
```

Git refused. The remote's `main` already contains a commit that developer 2's copy does not have, so accepting the push would erase it. The rule is that a push may only add to the remote's history, never discard it, and the fix is the merge from the previous section: bring the remote's commits in, combine them with yours, then push. `git pull` does the fetch and the merge. In this case both developers had appended to the end of the same file, and the pull stopped with a conflict:

On Git 2.43.0 with no settings, a plain `git pull origin main` does not get that far when the two histories have diverged. It stops with `hint: You have divergent branches and need to specify how to reconcile them` and asks you to choose between merging, rebasing, or allowing only fast-forwards. A rebase, which replays your commits on top of the remote's, is a different tool that this page does not cover. To merge, as in the previous section, ask for it explicitly:

```text
$ git pull --no-rebase origin main
Auto-merging batch.txt
CONFLICT (content): Merge conflict in batch.txt
```

I ran this form in the second clone. The file showed `extra 2` and `extra 1` between conflict markers. The resolution is the same as before: edit, `git add`, `git commit`, then push. The push rejection is the protection that fixes Wednesday's overwritten file, now enforced by the tool, not by good manners.

## 2.8.2.4 Where Cargo meets Git

Cargo, Rust's build tool, treats Git as part of the ecosystem in two ways. The first is that `cargo new` starts a repository for you. The Cargo documentation lists a `--vcs` option, "initialize a new VCS repository for the given version control system", with Git as the default, unless the folder is already inside a repository, in which case none is created. I ran `cargo new --lib ingest-core` and got a `.git` directory and a `.gitignore` whose single line is `/target`, the ignore rule from section 2.8.1.4. That is why a fresh Rust project's build output never shows up in `git status`.

The second is that a dependency can come from a Git repository. The Cargo Book says that "to depend on a library located in a git repository, the minimum information you need to specify is the location of the repository with the `git` key", and for a repository on GitHub that is an `https://` URL. I used a local path as the address, which Git also accepts, so that the experiment did not need a network. I made a library crate `ingest-core` with a function `host_of` and committed it. Then I made an application crate `app` with this line in its `Cargo.toml`:

```text
[dependencies]
ingest-core = { git = "file:///.../ingest-core" }
```

The `file:///.../` path is shortened here; it is the absolute path of the repository. `cargo build` fetched the repository, compiled the dependency and linked the application, which printed `Some("a.example")`. It also wrote `Cargo.lock`, and the entry for the dependency is the point of this section:

```text
name = "ingest-core"
version = "0.1.0"
source = "git+file:///.../ingest-core
         #6eafe50c56d110e6f7790df11897da3011ba8fc0"
```

Cargo recorded the dependency's exact commit, the 40-character hash after the `#`, which is the identity from section 2.8.1.2. The Cargo Book explains why, using this very example: if you depend on a repository without a commit and "there could be more commits to regex in the meantime, and my build would include new commits while yours would not. Therefore, we would get different builds." The lock file fixes that by recording the commit.

I tested it. I added a commit to `ingest-core` upstream, `48571eff...`, and ran `cargo build` again in `app`. It finished in 0.00 seconds without changing anything: `Cargo.lock` still named `6eafe50c`. The new commit became part of the build only when I asked for it with `cargo update`:

```text
$ cargo update
    Updating git repository `file://.../ingest-core`
    Updating ingest-core v0.1.0 (...#6eafe50c) -> #48571eff
```

A dependency can also be pinned on purpose. The Cargo Book says that with only the repository's address Cargo "assumes that we intend to use the latest commit on the default branch", and that `rev`, `tag` and `branch` make it more specific; "anything that is not a branch or a tag falls under `rev`", for instance a commit hash. I added `rev = "6eafe50c56d110e6f7790df11897da3011ba8fc0"` to the dependency and ran `cargo update`, which printed `Adding ingest-core v0.1.0 (...?rev=6eafe50c...#6eafe50c)` and `Removing ingest-core v0.1.0 (...#48571eff)`. The lock file went back to `6eafe50c`, and stayed there however many commits the upstream added later. The Cargo Book's advice on keeping this file is "when in doubt, check `Cargo.lock` into the version control system".

The connection is complete: the hash that identifies a commit in Git is the same string that identifies a dependency in a Rust build.

## 2.8.2.5 Try it yourself

1. A repository has commits A and B on `main`. A branch `topic` is created at B and gets commit C. Meanwhile `main` gets commit D. Draw the graph, and name the two parents of the merge commit.
2. After a conflicting merge, `git status --short` shows `UU batch.txt`. List what you have to do, in order, to finish the merge.
3. Your `Cargo.lock` names commit `6eafe50c` for a Git dependency, and upstream has since added two commits to its default branch. What does `cargo build` do, and what does `cargo update` do?
4. Why would a team prefer `rev = "<hash>"` to the bare repository address in a dependency, and what do they give up?

**Solutions.**

1. Graph (oldest at the bottom): A, B, then two lines, C on `topic` and D on `main`. The merge commit has parents D and C, in that order if the merge was run from `main`, as in the `git cat-file` output above where the first parent was the `main` commit `16e175f`.
2. Open the file and replace the marked block with the content you actually want, removing the `<<<<<<<`, `=======` and `>>>>>>>` lines. Run `git add` on the file to mark it resolved. Run `git commit` to create the merge commit. In the run above, those were the three steps that produced `f649a05`.
3. `cargo build` builds with `6eafe50c`, the commit in the lock file, and does not use the new commits. I saw it finish in 0.00 seconds with no change. `cargo update` fetches the repository again, picks the latest commit on the default branch, and rewrites the lock file; in my run it changed `#6eafe50c` to `#48571eff`.
4. A `rev` pins the exact commit even if the lock file is deleted or regenerated, so the dependency cannot move without someone editing `Cargo.toml`. They give up automatic updates: picking up a fix means finding the new hash and editing it by hand.

## Closing thought

Branches let several lines of work run at once, merging is where a person settles any disagreement between them, and a remote refuses anything that would discard someone else's history. Cargo leans on the same facts: a commit's hash names exactly one state of a project, so a lock file that records it can reproduce a build.

Last in this chapter, a note on how to get the most out of the rest of the roadmap: reading the compiler's errors.

## Sources

- [Pro Git, Chapter 3.1: Branches in a Nutshell](https://git-scm.com/book/en/v2/Git-Branching-Branches-in-a-Nutshell): the definition of a branch as a lightweight movable pointer to a commit.
- [Pro Git, Chapter 3.2: Basic Branching and Merging](https://git-scm.com/book/en/v2/Git-Branching-Basic-Branching-and-Merging): merge conflicts, the conflict markers and how to read them.
- [git-push documentation](https://git-scm.com/docs/git-push): pushing to a remote; the rejection message itself is quoted from my run.
- [The Cargo Book, Specifying Dependencies: Specifying dependencies from git repositories](https://doc.rust-lang.org/cargo/reference/specifying-dependencies.html#specifying-dependencies-from-git-repositories): the `git` key and the `branch`, `tag` and `rev` keys, and the default of the latest commit on the default branch.
- [The Cargo Book, Cargo.toml vs Cargo.lock](https://doc.rust-lang.org/cargo/guide/cargo-toml-vs-cargo-lock.html): why the lock file records exact versions, using a Git dependency as its example, and the advice to check `Cargo.lock` into version control.
- [The Cargo Book, `cargo new`](https://doc.rust-lang.org/cargo/commands/cargo-new.html): the `--vcs` option.

All Git outputs were produced by Git 2.43.0 on Linux in scratch repositories; the hashes of commits depend on timestamps and will differ if you repeat the steps. All Cargo outputs came from Cargo 1.100.1, and the dependency repository was a local path, so the experiment shows how Cargo treats a Git dependency, not how a particular hosting service behaves. Paths are shortened with `...`, the `git cat-file` timestamps are replaced by `<time>`, the `source` line of the lock file is wrapped onto two lines, and Git's own message lines are left at their original width. The two developers and their line-1 disagreement are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
