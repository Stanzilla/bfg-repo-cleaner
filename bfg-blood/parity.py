"""Compares this port with BFG 1.15.0 on the sample repositories of upstream, and on input that both must refuse.

Usage: python3 parity.py [BFG_BINARY]

The first run downloads the jar and the repositories to `upstream`.
"""

import difflib
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UPSTREAM = ROOT / "upstream"
SOURCES = UPSTREAM / "sources"
CLI = SOURCES / "bfg/src/test/resources/sample-repos"
LIBRARY = SOURCES / "bfg-library/src/test/resources/sample-repos"
JAR = UPSTREAM / "bfg-1.15.0.jar"
JAR_URL = "https://repo1.maven.org/maven2/com/madgag/bfg/1.15.0/bfg-1.15.0.jar"
JAR_SHA256 = "dfe2885adc2916379093f02a80181200536856c9a987bf21c492e452adefef7a"

FILES = {
    "ids": "db59d8e3ef05f9a4ff33612967cdfba61540bf85\n86f9f252ed7fe3cf2446a0d3d330a60031f5704b\n",
    "literal": "sausage\nkey===>id=\n1231==>\n",
    "regex": "regex:(\\w+)\\s+(\\w+)==>$2 $1\nregex:(?i)the==>T\\$HE\nglob:*x*\nregex:e$==>E\n",
    "encodings": "facile\nregex:\\d+==>#\nregex:.$==>END\n",
    "bad_ids": "nope\n",
    "bad_regex": "regex:(a\n",
    "bad_group": "regex:(\\w)==>$2\n",
    "not_utf8": "a\udcffb\n",
}

CASES = [
    (CLI, "exampleWithInitialCleanHistory", "--strip-blobs-bigger-than 1K"),
    (CLI, "example", "--strip-blobs-bigger-than 512B"),
    (CLI, "example", "--strip-biggest-blobs 1 --private"),
    (CLI, "example", "-D *ero* -p master,early-release"),
    (CLI, "example", "--no-blob-protection -rt {regex}"),
    (CLI, "example", "--strip-blobs-with-ids {ids}"),
    (CLI, "folder-example", "--delete-files {{credentials,passwords}}.txt"),
    (CLI, "folder-example", "--delete-folders secret-files --no-blob-protection"),
    (CLI, "folder-example", "--replace-text {literal} --no-blob-protection -fi *.txt -fe cred*"),
    (CLI, "folder-example", "--replace-text {regex}"),
    (CLI, "moreThanOneBigBlobWithTheSameSize", "--strip-blobs-bigger-than 512B"),
    (CLI, "repoWithBigBlobs", "--convert-to-git-lfs *.png --no-blob-protection"),
    (CLI, "repoWithBigBlobs", "--convert-to-git-lfs *.png -B 1"),
    (CLI, "badRepoContainingDotGitFolder", "--delete-folders .git --no-blob-protection"),
    (CLI, "annotatedTagExample", "--strip-blobs-bigger-than 10B --protect-blobs-from chapter1"),
    (CLI, "annotatedTagExample", "--strip-blobs-bigger-than 10B --no-blob-protection"),
    (CLI, "branchNameWithASlash", "--delete-files bar --protect-blobs-from feature/slashes-are-ugly"),
    (CLI, "usedToHaveASubmodule", "--delete-folders shared"),
    (CLI, "unwantedSubmodule", "--delete-folders bar --delete-files foo.txt"),
    (CLI, "badEncoding", "--no-blob-protection --delete-files test.txt"),
    (CLI, "corruptTreeDupFileName", "--fix-filename-duplicates-preferring tree"),
    (CLI, "corruptTreeDupFileName", "--fix-filename-duplicates-preferring blob --no-blob-protection"),
    (CLI, "huge10MBCommitMessage", "--strip-blobs-bigger-than 1K --massive-non-file-objects-sized-up-to 20M"),
    (LIBRARY, "deep-history.zip", "--delete-files foo --no-blob-protection"),
    (LIBRARY, "encodings", "--no-blob-protection --replace-text {encodings}"),
    (LIBRARY, "encodings", "--no-blob-protection --replace-text {regex}"),
    (LIBRARY, "footers", "--delete-files foo.txt --no-blob-protection"),
    (LIBRARY, "footers", "--convert-to-git-lfs * --no-blob-protection --strip-blobs-bigger-than 20B"),
    (LIBRARY, "taleOfTwoBranches", "--delete-files sin"),
    (LIBRARY, "taleOfTwoBranches", "--strip-biggest-blobs 2 --no-blob-protection"),
    (LIBRARY, "example", "--convert-to-git-lfs *ero* --no-blob-protection"),
    (CLI, "example", "--strict-object-checking --strip-blobs-bigger-than 512B"),
    (CLI, "annotatedTagExample", "--strict-object-checking --strip-blobs-bigger-than 10B --no-blob-protection"),
    (None, "folder named .git", "--delete-files a --no-blob-protection"),
    (CLI, "example/.git", "--strip-blobs-bigger-than 512B"),
    (None, "alternate objects", "--delete-files a --no-blob-protection"),
    (None, "attributes with carriage returns", "--convert-to-git-lfs *.bin --no-blob-protection"),
    (None, "large file with a Latin-1 name", "-b 50B --no-blob-protection"),
    (None, "packed and loose refs", "--delete-files a --no-blob-protection"),
    (None, "cleaned before", "-b 50B --no-blob-protection"),
    (None, "author without email", "--strict-object-checking --delete-files a --no-blob-protection"),
]

# Repository, options, the reason that the original gives, and the reason that this port gives.
REFUSALS = [
    (CLI, "example", "--nope", "Unknown option --nope", "Unknown option --nope"),
    (CLI, "example", "one", "Unknown argument", "Unknown argument"),
    (CLI, "example", "-b 1K -b 2K", "Unknown option -b", "Option -b is given more than once"),
    (CLI, "example", "-B x", "expects a number", "expects a number"),
    (CLI, "example", "-b 12", "Size unit is missing", "Size unit is missing"),
    (CLI, "example", "-D a/b", "Can only match on filename", "Can only match on filename"),
    (CLI, "example", "-D {{a --no-blob-protection", "Missing '}", "missing '}'"),
    (CLI, "example", "--convert-to-git-lfs {{a --no-blob-protection", "Missing '}", "missing '}'"),
    (CLI, "example", "--fix-filename-duplicates-preferring x", "should be 'tree' or 'blob'", "should be 'tree' or 'blob'"),
    (CLI, "example", "-bi {bad_ids}", "Invalid id: nope", "'nope' in "),
    (CLI, "example", "-rt {bad_regex} --no-blob-protection", "Unclosed group", "Can't use the regular expression '(a'"),
    (CLI, "example", "-rt {bad_group} --no-blob-protection", "No group 2", "Illegal group reference"),
    (CLI, "example", "-rt {not_utf8}", "--replace-text failed", "is not UTF-8 text"),
    (CLI, "example", "", "Please specify tasks", "Please specify tasks"),
    (CLI, "example", "-D a -p nothere", "Couldn't find 'nothere'", "Couldn't find 'nothere'"),
    (None, "no repository", "-D a", "is not a valid Git repository", "is not a valid Git repository"),
    (None, "no refs", "-D a --no-blob-protection", "Can't find any refs", "Can't find any refs"),
    (None, "folder named .git", "-D a --no-blob-protection --strict-object-checking", "invalid name '.git'", "the name '.git' is not permitted"),
]


# On Windows the original writes a report to a file name with the `/` of the ref, and stops.
FAILS_ON_WINDOWS = ["branchNameWithASlash"]


def get_upstream():
    UPSTREAM.mkdir(exist_ok=True)
    if not SOURCES.exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "v1.15.0", "-c", "advice.detachedHead=false", "https://github.com/rtyley/bfg-repo-cleaner.git", str(SOURCES)], check=True)
    if not JAR.exists():
        subprocess.run(["curl", "-fsSL", "-o", str(JAR), JAR_URL], check=True)
    if hashlib.sha256(JAR.read_bytes()).hexdigest() != JAR_SHA256:
        sys.exit(f"{JAR} is not the released jar. Delete it and try again.")


def output_of(command):
    return subprocess.run(command, capture_output=True, text=True, errors="replace").stdout


def normal(text, folder):
    text = text.replace(str(folder.resolve()), "DIR").replace(str(folder), "DIR")
    if os.name == "nt":
        text = text.replace("\\", "/")
    text = re.sub(r"\d{4}-\d\d-\d\d/\d\d-\d\d-\d\d", "TIME", text)
    text = re.sub(r"completed in [\d,]+ ms", "completed", text)
    text = re.sub(r"^bfg \d.*", "bfg VERSION", text, flags=re.M)
    # The original adds blobs of equal size only once to this total.
    text = re.sub(r"\(unpacked\)=\d+", "(unpacked)=TOTAL", text)
    # The original prints the members of a set in no fixed order.
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return "\n".join(sorted(" | ".join(", ".join(sorted(cell.split(", "))) for cell in line.split(" | ")) for line in lines))


def make_repo(repo, name):
    repo.mkdir()
    if name == "no repository":
        return
    subprocess.run(["git", "init", "-q", "--bare", str(repo)], check=True)
    if name == "no refs":
        return

    def add(kind, raw):
        # Git refuses to write some of these objects without `--literally`.
        command = ["git", "-C", str(repo), "hash-object", "-t", kind, "-w", "--stdin", "--literally"]
        return subprocess.run(command, input=raw, capture_output=True, check=True).stdout.decode().strip()

    blob = bytes.fromhex(add("blob", b"text" * 20))
    folder = bytes.fromhex(add("tree", b"100644 b\0" + blob))
    folder_name = b".git" if name == "folder named .git" else b"c"
    tree = add("tree", b"40000 " + folder_name + b"\0" + folder + b"100644 a\0" + blob)
    email = b"" if name == "author without email" else b" <a>"
    commit = add("commit", b"tree " + tree.encode() + b"\nauthor A" + email + b" 1 +0000\ncommitter A <a> 1 +0000\n\nm\n")
    subprocess.run(["git", "-C", str(repo), "update-ref", "refs/heads/main", commit], check=True)
    subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    if name == "cleaned before":
        # The old commits stay in the packfile, and the messages of the new commits name them.
        child = add("commit", b"tree " + tree.encode() + b"\nparent " + commit.encode() + b"\nauthor A <a> 2 +0000\ncommitter A <a> 2 +0000\n\nRevert " + commit.encode() + b"\n")
        subprocess.run(["git", "-C", str(repo), "update-ref", "refs/heads/main", child], check=True)
        subprocess.run(["git", "-C", str(repo), "gc", "-q"], check=True)
        subprocess.run([BINARY, "-b", "50B", "--no-blob-protection", str(repo)], capture_output=True, check=True)
        shutil.rmtree(f"{repo}.bfg-report")
    if name == "large file with a Latin-1 name":
        child = add("commit", b"tree " + add("tree", b"100644 caf\xe9\0" + blob).encode() + b"\nauthor A <a> 2 +0000\ncommitter A <a> 2 +0000\n\nm\n")
        subprocess.run(["git", "-C", str(repo), "update-ref", "refs/heads/main", child], check=True)
        subprocess.run(["git", "-C", str(repo), "gc", "-q"], check=True)
    if name == "attributes with carriage returns":
        entries = b"100644 .gitattributes\0" + bytes.fromhex(add("blob", b"*.a text\r*.b text\r\n*.c text\n")) + b"100644 a.bin\0" + bytes.fromhex(add("blob", b"\0" * 600))
        child = add("commit", b"tree " + add("tree", entries).encode() + b"\nauthor A <a> 2 +0000\ncommitter A <a> 2 +0000\n\nm\n")
        subprocess.run(["git", "-C", str(repo), "update-ref", "refs/heads/main", child], check=True)
    if name == "packed and loose refs":
        tag = add("tag", b"object " + commit.encode() + b"\ntype commit\ntag v1\ntagger A <a> 1 +0000\n\nm\n")
        for ref, target in (("refs/tags/v1", tag), ("refs/heads/a/b", commit), ("refs/keep/blob", blob.hex())):
            subprocess.run(["git", "-C", str(repo), "update-ref", ref, target], check=True)
        subprocess.run(["git", "-C", str(repo), "pack-refs", "--all"], check=True)
        child = add("commit", b"tree " + tree.encode() + b"\nparent " + commit.encode() + b"\nauthor A <a> 2 +0000\ncommitter A <a> 2 +0000\n\nm\n")
        for ref in ("refs/heads/main", "refs/heads/new"):
            subprocess.run(["git", "-C", str(repo), "update-ref", ref, child], check=True)
    if name == "alternate objects":
        (repo / "objects").rename(repo.parent / "shared")
        (repo / "objects/info").mkdir(parents=True)
        (repo / "objects/info/alternates").write_text("../../shared\n")


def prepare(source, name, folder):
    repo = folder / "r.git"
    if source:
        zip_name = name.removesuffix("/.git")
        with zipfile.ZipFile(source / (name if name.endswith(".zip") else f"{zip_name}.git.zip")) as z:
            z.extractall(repo if zip_name == name else repo / ".git")
        if zip_name != name:
            subprocess.run(["git", "-C", str(repo), "config", "core.bare", "false"], check=True)
    else:
        make_repo(repo, name)
    for file, text in FILES.items():
        (folder / file).write_text(text, errors="surrogateescape")
    return repo


def run_on(program, options, repo):
    paths = {name: repo.parent / name for name in FILES}
    # On Windows `java` replaces `*` with the files of the current folder.
    empty = repo.parent / "empty"
    empty.mkdir()
    return subprocess.run([*program, *(o.format(**paths) for o in options.split()), str(repo)], cwd=empty, capture_output=True, text=True, errors="replace")


def observe(program, source, name, options, folder):
    repo = prepare(source, name, folder)
    run = run_on(program, options, repo)
    seen = {
        "refs": output_of(["git", "-C", str(repo), "show-ref", "--head", "--dereference"]),
        "history": output_of(["git", "-C", str(repo), "log", "--all", "--format=raw", "--stat"]),
        "output": normal(run.stdout, folder),
    }
    for report in sorted(folder.glob("r.git.bfg-report/*/*/**/*")):
        if report.is_file() and report.name != "cache-stats.txt":
            seen[report.name] = "\n".join(sorted(report.read_text(errors="replace").splitlines()))
    for stored in sorted(repo.glob("lfs/objects/*/*/*")):
        seen[stored.name] = str(stored.stat().st_size)
    return seen, run


def observe_original(source, name, options):
    # On Windows, the original sometimes stops because it can't write an object (AccessDeniedException).
    for _ in range(5):
        with tempfile.TemporaryDirectory() as folder:
            seen, run = observe(JAVA, source, name, options, Path(folder))
        if "Unable to create new object" not in run.stderr:
            break
        print("The original could not write an object:", name, options)
    return seen, run


def compare(case):
    source, name, options = case
    # Each program has its own folder, so they can run at the same time.
    with tempfile.TemporaryDirectory() as folder:
        java_job = PAIRS.submit(observe_original, source, name, options)
        blood, blood_run = observe([BINARY], source, name, options, Path(folder))
        java, java_run = java_job.result()
    problems = []
    for key in sorted(java.keys() | blood.keys()):
        if java.get(key) != blood.get(key):
            lines = difflib.unified_diff(java.get(key, "").splitlines(), blood.get(key, "").splitlines(), f"java {key}", f"blood {key}", lineterm="", n=0)
            problems += [line[:200] for line in list(lines)[:14]]
    if problems:
        errors = [line for line in java_run.stderr.splitlines() if "Exception" in line or "Error" in line]
        problems += [f"java stderr: {errors[:5]}", f"blood stderr: {blood_run.stderr[-300:]!r}"]
    changed = "object ids were changed" in java["output"]
    return f"{name} {options}", changed, problems


def refuse(case):
    source, name, options, java_reason, blood_reason = case
    problems = []
    for program, reason in ((JAVA, java_reason), ([BINARY], blood_reason)):
        with tempfile.TemporaryDirectory() as folder:
            repo = prepare(source, name, Path(folder))
            refs = output_of(["git", "-C", str(repo), "show-ref", "--head"])
            run = run_on(program, options, repo)
            if reason not in run.stdout + run.stderr:
                problems.append(f"{program[0]} does not say {reason!r}: {run.stderr[:1500]!r}")
            if output_of(["git", "-C", str(repo), "show-ref", "--head"]) != refs:
                problems.append(f"{program[0]} changed a ref")
    if run.returncode != 1:
        problems.append(f"the exit code of the port is {run.returncode}")
    return f"refuses {name} {options}", True, problems


if __name__ == "__main__":
    JAVA = ["java", "-Dfile.encoding=UTF-8", "-jar", str(JAR)]
    BINARY = str(Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "bfg").resolve())
    get_upstream()
    if os.name == "nt":
        CASES = [case for case in CASES if case[1] not in FAILS_ON_WINDOWS]
    with ThreadPoolExecutor(4) as pool, ThreadPoolExecutor(4) as PAIRS:
        results = [*pool.map(compare, CASES), *pool.map(refuse, REFUSALS)]
    for title, changed, problems in results:
        print("FAIL" if problems else "ok  ", title, "" if changed else "(no change in either)")
        for line in problems:
            print("       ", line)
    failed = sum(bool(p) for _, _, p in results)
    print(f"{len(results) - failed} of {len(results)} cases are equal")
    sys.exit(failed > 0)
