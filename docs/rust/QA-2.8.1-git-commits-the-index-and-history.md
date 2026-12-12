# 2.8.1 Git, Part One: Snapshots, the Index, and History

The ingest team keeps its sample batches and its tool in a shared folder. On Tuesday, a developer tidies `batch.txt` and saves over it. On Wednesday, a second developer, who had made a different edit to a copy of the same file, copies it back and overwrites Tuesday's work. By Thursday the folder holds `batch.txt`, `batch_final.txt`, `batch_final_v2.txt` and `batch_FINAL_really.txt`, and nobody can say which one is current or what changed between them.

The team does not need a better naming scheme. It needs a record: every saved state labelled, any two states comparable, any earlier state recoverable, and nobody's work lost by someone else's save. That is what a **version control system** provides, and **Git** is the one almost every Rust project, and every Git host that Cargo reaches, uses. This is the first of two pages on it. It builds up what a commit is and how Git stores one. The second page covers branches, merging, remotes, and the way Cargo uses all of it. The outputs below came from Git 2.43.0 in a scratch repository, with a placeholder identity (`Test <test@example.invalid>`) set for the commits.

## 2.8.1.1 Three places a change can be

Start a repository for the batch file. `git init` makes an empty one, and `git status` reports what Git sees. After creating `batch.txt`:

```text
$ git init
$ printf 'host: a.example\n' > batch.txt
$ git status --short
?? batch.txt
```

The two question marks mean "untracked": the file exists, and Git has not been told to record it. To record it, you do two things, and the gap between them is the idea that makes Git different from "save". The Pro Git book describes three states: **modified** means "you have changed the file but have not committed it to your database yet", **staged** means "you have marked a modified file in its current version to go into your next commit snapshot", and **committed** means "the data is safely stored in your local database". The command `git add` moves a change from the working folder to the staging area, which is also called the **index**, and `git commit` stores whatever is staged:

```text
$ git add batch.txt
$ git status --short
A  batch.txt
$ git commit -m "Add first batch"
$ git log --oneline
c065459 Add first batch
```

The `A` in the first column says the file is staged as newly added. Why have a staging step at all? Because you rarely want a commit to contain everything you have touched. A developer who fixes a bug and, while there, reformats a file can stage the fix and commit it, then stage the formatting and commit that separately, so that each commit says one thing. The index is where you assemble the next commit.

```text
   working folder        index (staging)         repository
  +--------------+  add  +--------------+ commit +------------+
  | files you    | ----> | the next     | -----> | history of |
  | are editing  |       | snapshot     |        | commits    |
  +--------------+       +--------------+        +------------+
         ^                                              |
         +---------------- checkout/switch -------------+
```

## 2.8.1.2 What a commit actually is

`git log --oneline` printed `c065459`, a short form of a long identifier. The full identifier of that commit, from `git rev-parse HEAD`, was `c0654596d1dcdf6d935a7823615f0569d407e46c`, 40 hexadecimal digits. The Pro Git book says it is a SHA-1 hash, "a 40-character string composed of hexadecimal characters" calculated from the contents, and that Git "stores everything in its database not by file name but by the hash value of its contents". The section on Git objects names the consequence: "Git is a content-addressable filesystem", a key-value store where the key is derived from the content you insert.

That sentence can be checked, and the checking explains how Git saves space and detects change. `git cat-file -p` prints an object in Git's database. The commit first:

```text
$ git cat-file -p HEAD
tree 9aa3cd59a8470f90e2cea8d8acb5ece662a8a5d2
author Test <test@example.invalid> <time>
committer Test <test@example.invalid> <time>

Add first batch
```

(I replaced the timestamp and time zone with `<time>`.) A commit holds a pointer to a **tree**, the snapshot of the whole project, plus who made it and a message. Follow the pointer:

```text
$ git cat-file -p 9aa3cd59
100644 blob 6c090eaf21072b393db9a641f47b2931efc350f2 batch.txt
$ git cat-file -p 6c090eaf
host: a.example
```

The tree lists each file name with the hash of a **blob**, the file's content. The last command asks for the blob by its hash and gets the file's text back. Every part of a repository is an object like these. Three kinds matter here: blobs for file contents, trees for directories, and commits for snapshots.

Because the key comes from the content, identical content has the same key. I added a line to `batch.txt`, committed it, and copied the file to `copy.txt`:

```text
$ git ls-files -s
100644 9cc1d4f9f38cafb3f0d38eac9ac0e5b66f3559fc 0   batch.txt
100644 9cc1d4f9f38cafb3f0d38eac9ac0e5b66f3559fc 0   copy.txt
```

Two files, one hash, and so one blob in the database. This is the Pro Git book's point about efficiency: "if files have not changed, Git doesn't store the file again, just a link to the previous identical file it has already stored". It also means a tiny change gives a new, unrelated hash. I hashed the original line with and without its trailing newline:

```text
host: a.example\n    6c090eaf21072b393db9a641f47b2931efc350f2
host: a.example      2e0b4a177dc48bb71b031bf2e6737ab6b072da3d
```

One missing byte gave a completely different value. So you cannot change a stored file without the hash changing, and a commit that points at that hash cannot stay the same either. That is the sense of the Pro Git book's remark that "you can't lose information in transit or get file corruption without Git being able to detect it".

## 2.8.1.3 History is a chain

A second commit stores a pointer to the first. I printed the commit that added the `body 1` line:

```text
$ git cat-file -p 63e3856
tree fba42b9bb5e3763e47710972dc7601af4c040a49
parent c0654596d1dcdf6d935a7823615f0569d407e46c
author Test <test@example.invalid> <time>
committer Test <test@example.invalid> <time>

Add body line
```

The new line is `parent`, and its value is the full hash of the first commit, `c0654596...`. That link makes history a chain: each commit points to the one before it, and because a commit's hash is computed from its contents, including the parent's hash, changing an old commit would change every commit after it. `git log` walks the chain.

To see what changed between two states, `git diff` compares them. With the extra line added in the working folder:

```text
$ git diff
diff --git a/batch.txt b/batch.txt
index 6c090ea..9cc1d4f 100644
--- a/batch.txt
+++ b/batch.txt
@@ -1 +1,2 @@
 host: a.example
+body 1
```

Read it from the bottom. A line starting with `+` was added; unchanged lines start with a space; the `@@` line says "line 1 of the old file, line 1 and 2 of the new". The `index` line is the two blob hashes from above, `6c090ea` before and `9cc1d4f` after: the diff is a comparison of two stored objects.

The old state is also recoverable. I asked for the first version of the file from its commit:

```text
$ git show c065459:batch.txt
host: a.example
```

That is the answer to Wednesday's overwritten edit: nothing was lost, because every committed state is an object that remains in the database.

## 2.8.1.4 What not to track

Not every file belongs in history. A Rust project's build output lives in a directory named `target/`, which can be large and which any machine can regenerate. After I created `target/debug.o`, `git status --short` listed `?? target/`, so Git would offer to track it. A **`.gitignore`** file lists patterns that Git should leave alone. The `.gitignore` manual describes it as specifying "intentionally untracked files that Git should ignore". I wrote one line, `/target`, and the status changed:

```text
$ echo '/target' > .gitignore
$ git status --short
?? .gitignore
```

The `target/` directory disappeared from the list, and the `.gitignore` file itself is shown as new, because it should be committed, so that everyone who clones the repository shares the same rules. The leading slash anchors the pattern to the repository's top level.

## 2.8.1.5 Try it yourself

1. Create two files in a new repository with the same content and add both. Predict what `git ls-files -s` shows, and then check.
2. What does `git commit` do if you have changed a file but never run `git add`? What does `git status --short` show for a changed-but-unstaged file, and for a staged one?
3. After three commits, how would you see the content of the file as it was in the first commit, and how would you see what the second commit changed?
4. A teammate asks why `batch.txt` with and without a trailing newline are "different files" to Git when they look the same on screen. Answer using the hash experiment.

**Solutions.**

1. Both lines of `git ls-files -s` show the same hash, since the content is identical, as in the `batch.txt` and `copy.txt` listing: `9cc1d4f...` twice. There is one blob in the database with two names pointing at it.
2. Nothing is committed for that file, because commit stores the index, and the change was never staged. `git status --short` showed ` M f` (a space, then M) for a modified-but-unstaged file, `M  f` after `git add`, and `MM f` when I changed it again after staging. The first column is the index and the second is the working folder. The earlier output, `A  batch.txt` for a staged new file and `?? batch.txt` for an untracked one, uses the same two columns.
3. `git show <first-commit>:batch.txt` prints the old content, as `git show c065459:batch.txt` printed `host: a.example`. To see what a commit changed, `git show <commit>` prints its message and its diff against its parent.
4. Git hashes bytes, not appearances. A trailing newline is one more byte, and the two files hash to `6c090ea...` and `2e0b4a1...`. A different hash means a different blob, so Git treats them as different contents, and its `diff` marks the last line as changed.

## Closing thought

A commit is a labelled snapshot, named by a hash of its contents, pointing at the snapshot before it. Everything else Git does, comparing, recovering, detecting damage, follows from that single fact.

Next, what happens when two people commit different changes to the same line, and how Cargo uses these hashes.

## Sources

- [Pro Git, Chapter 1.3: What is Git?](https://git-scm.com/book/en/v2/Getting-Started-What-is-Git%3F): snapshots, the SHA-1 checksum, the three states (modified, staged, committed).
- [Pro Git, Chapter 10.2: Git Objects](https://git-scm.com/book/en/v2/Git-Internals-Git-Objects): Git as a content-addressable filesystem, and the blob, tree and commit objects.
- [gitignore documentation](https://git-scm.com/docs/gitignore): that a `.gitignore` file specifies intentionally untracked files that Git should ignore.
- [git-cat-file and git-hash-object](https://git-scm.com/docs/git-cat-file): the commands used to print objects and compute hashes.

All outputs came from Git 2.43.0 in a scratch repository on Linux, with the commit time and zone replaced by `<time>`. Commit hashes depend on the timestamp and will differ on any rerun, while blob hashes depend only on the content and will be the same. The shared folder, the overwritten file and the four file names are a hypothetical scenario that continues the ingest service.

Verified on: 2026-12-12
