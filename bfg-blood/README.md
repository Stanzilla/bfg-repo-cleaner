# BFG Repo-Cleaner in Blood

This package is a port of The BFG command line to [Blood](https://github.com/anomalyco/blood). It has the same options as the Scala version, and it gives rewritten commits, trees and tags the same ids.

```
blood build
./bfg --strip-blobs-bigger-than 1M --replace-text banned.txt repo.git
```

## Checks

```
blood test
python3 parity.py
```

`blood test` includes a proof for each validation of the options, the expressions and the strict object checks. A proof gives the validation every list of words up to a fixed length, and compares each answer with the answer of the original. The proof does not cover longer inputs or other words. The words and the answers of BFG 1.15.0 are in `verdicts_tests.blood`. To write that file again, use `Verdicts.java` from commit `9112800`.

`parity.py` runs this program and the original BFG 1.15.0 on the sample repositories of [upstream](https://github.com/rtyley/bfg-repo-cleaner). It needs Git, curl and Java 11 or newer, and the first run downloads the jar and the repositories. It compares the refs, the history, the reports and the printed output. It also gives both programs input that they must refuse, and makes sure that each one gives the reason and changes no ref. The case with 10,001 commits can take two minutes, because the jar is slow on it.

## Speed

These are single runs on an ARM64 Mac:

| Task | This port | Alternative |
| --- | --- | --- |
| Delete a file from 607 commits | 3 s | `git filter-branch`: 56 s |
| `-b 50K` on 607 commits | 0.4 s | Scala version: 1.5 s |
| `-b 50K` on 7,167 commits with a 257 MiB pack | 64 s, 90 MB of memory | Scala version: 24 s, 2.4 GB of memory |

The port is slower on large repositories, because Blood's Git package opens a pack file again for each part that it reads.

## Release

1. Change the version in `package.blood` and `main.blood`.
2. Push a tag with the same version, for example `v2.0.0`.

CI then runs all checks, attests the three programs and publishes them as a GitHub release.

## Differences from the Scala version

- The exit code is 1 after an error. The Scala version often exits with 0.
- `Total size (unpacked)` counts every blob. The Scala version counts blobs of equal size only once.
- `cache-stats.txt` is not written, because it describes the JVM caches.
- Regular expressions run on the Blood engine. `(?i)` ignores case for all letters, not only ASCII letters. The flags `x`, `u`, `d` and `U`, nested character classes, `&&`, octal escapes and references to groups that do not exist give an error.
- Negative sizes and counts give an error, and so does a value for an option that takes none, such as `--private=no`. The Scala version accepts them.
- An expression that needs too many steps on a line stops the run before any ref changes.
- The line numbers of protected dirt can differ in long changed ranges, because the diff algorithm is different.
- A repository that The BFG processed before is pruned with `git gc`, so that case needs Git on the `PATH`. Git can then put unused blobs in a packfile, and `--strip-biggest-blobs` counts them.
- Repositories with SHA-256 ids are refused with a clear message.
