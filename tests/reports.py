#!/usr/bin/env python3
"""Gate `reports` (AT-19, plan doc 04 §3): what npkar says about an archive is what somebody else finds in it.

    reports.py [COUNT] [--from N] [-j N] [--without-system]

`t --json` and `--check` are compared with tests/ar_audit.py, which shares no code with npkar: for archives of both reference tools, for each
planted fault of the audit, and for COUNT numbered archives of every kind, 2,000 if it isn't said, most of them damaged. Every list and
every report of --json-diag has to fit the schema of the plan. `--check` also has to find nothing in the libraries of this system.

The audit is stricter: it takes nothing but what a reference tool writes. EXCEPT has what it alone finds, and MORE what only --check does.
"""
import argparse
import concurrent.futures
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import ar_audit  # noqa: E402
import malformed  # noqa: E402
import model  # noqa: E402
import objects  # noqa: E402

NPKAR = os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar"))
SCHEMA = json.loads((ROOT / "roadmap/plan/npkar-contracts.schema.json").read_text())
AT_ONCE = 100  # archives for one task of a worker

# What the audit finds and --check doesn't mind, since some archiver writes it, or no reader stumbles over it
EXCEPT = [  # the kinds, None for all, and what the audit says
    ("Apple's and the BSDs' tools write short names into the header", None, r".* is no name of this kind, or longer than the member"),
    ("without an index and a table, nobody has to write a slash", None, r".* is no name that this kind has in a header"),
    ("old tools wrote an owner and a mode for the index", None, r"the (owner|group|mode) of '(/|/SYM64/|__\.SYMDEF(_64)?)' is '(0|[1-9]\d*|) *'"),
    ("the padding may stand behind the table and not count", None, r"the table is filled with '', not '\\n'"),
    ("an archive of macOS has an index in any case, and one without objects looks like one of the BSDs", ["Bsd"], "there's an index, but no member is an object"),
    ("Microsoft's tools leave out owners", ["Coff"], r"the (owner|group) of .* is ' *'"),
    ("and they write a date and a mode for the table", ["Coff"], r"the (date|owner|group|mode) of '//' is '(0|-?[1-9]\d*|) *'")]
# What --check finds, and the audit leaves to those who ask for it
MORE = {
    "S leaves the index out on purpose": r"there's no index, though members have symbols: \d+",
    "the audit doesn't look at the files of a thin archive": r"it has \d+ bytes, and the archive says \d+|its (file|archive) can't be read: .*|there's no file at its path",
    "the audit goes by the contents, which tell more": r"its contents don't begin and end at a multiple of 8, as macOS wants it"}
ABOUT_INDEX = r"the index (isn't right for|has|doesn't have) .*"
# Where these two read an archive differently, their lists can't be the same: an odd name, a size with spaces in front, more indexes than usual, or one
# that says nothing
READ_OTHERWISE = r"name|special member|the size and the end of the header|symbols are more than"
SYSTEM = ["/usr/lib", "/usr/lib64", "/usr/lib32", "/usr/local/lib"]
MOST_BYTES = 200_000_000  # of the system's libraries, the small ones first: some machines have thousands


# --- the schema -----------------------------------------------------------------------------------------------------


def misfits(value, rule, at="$"):
    """Where a value doesn't fit a rule of the schema. These are all the words that the schema of the plan uses; another one is an error."""
    kinds = {"object": dict, "array": list, "string": str, "integer": int, "null": type(None)}
    for word, want in rule.items():
        wrong, inner = False, []
        if word == "$ref":
            inner = misfits(value, SCHEMA["$defs"][want.rsplit("/", 1)[1]], at)
        elif word == "type":
            wrong = not isinstance(value, kinds[want]) or isinstance(value, bool)
        elif word == "enum":
            wrong = value not in want
        elif word == "oneOf":
            wrong = sum(not list(misfits(value, one, at)) for one in want) != 1
        elif word == "required":
            wrong = isinstance(value, dict) and not set(want) <= set(value)
        elif word == "additionalProperties":
            wrong = isinstance(value, dict) and not want and not set(value) <= set(rule["properties"])
        elif word == "properties":
            inner = [m for key, one in want.items() if isinstance(value, dict) and key in value for m in misfits(value[key], one, f"{at}.{key}")]
        elif word == "items":
            inner = [m for i, one in enumerate(value if isinstance(value, list) else []) for m in misfits(one, want, f"{at}[{i}]")]
        elif word == "minimum":
            wrong = isinstance(value, int) and value < want
        elif word == "maximum":
            wrong = isinstance(value, int) and value > want
        elif word == "minLength":
            wrong = isinstance(value, str) and len(value) < want
        elif word == "pattern":
            wrong = isinstance(value, str) and not re.search(want, value)
        elif word != "description":
            raise ValueError(f"the schema has the word {word}, and this program doesn't know it")
        yield from inner
        if wrong:
            yield f"{at}: {str(value)[:80]!r} doesn't fit {word} {str(want)[:80]}"


def fits(text, name):
    """A value from JSON text, and what's wrong with it."""
    try:
        value = json.loads(text)
    except ValueError as error:
        return None, [f"this is no JSON: {error}: {text[:200]!r}"]
    return value, list(misfits(value, SCHEMA["$defs"][name]))


# --- one archive -----------------------------------------------------------------------------------------------------


def npkar(folder, *words):
    return subprocess.run([NPKAR, *words], cwd=folder, capture_output=True, timeout=60, stdin=subprocess.DEVNULL)


def known(text, forms):
    zeros = re.fullmatch(r"(\d+) zeros are behind the name .*, not (\d+)", text, re.DOTALL)
    if zeros and (int(zeros[1]) - int(zeros[2])) % 8 == 0:
        return True  # more than it takes, but the contents begin at a multiple of 8 all the same
    return any(re.fullmatch(form, text, re.DOTALL) for form in forms)


def has_damaged_object(folder, archive):
    """Whether llvm-nm takes a member for an object and can't read it, or doesn't know what one of its symbols is. The audit can't tell which
    symbols it has then."""
    ran = subprocess.run([os.path.join(ar_audit.LLVM, "llvm-nm"), "-g", archive], cwd=folder, capture_output=True, text=True, errors="replace")
    return " ? " in ran.stdout or any("error:" in line and "not recognized as a valid object" not in line for line in ran.stderr.splitlines())


def gnu_finds_it_too(folder, archive):
    """Whether GNU ar, asked for a new index, makes another one than is there. It knows no other kinds than the usual one."""
    if ar_audit.read(os.path.join(folder, archive), ar_audit.ignore).kind not in ("Gnu", "GnuThin"):
        return False
    shutil.copyfile(os.path.join(folder, archive), os.path.join(folder, "new.a"))
    if subprocess.run(["ar", "s", "new.a"], cwd=folder, capture_output=True).returncode:
        return False
    old, new = (ar_audit.listing(os.path.join(folder, name))["index"] for name in (archive, "new.a"))
    return old != new


def index_is_new(folder, archive):
    """Whether npkar would make the index that's there. An object may be damaged so that llvm-nm doesn't read it and npkar does."""
    shutil.copyfile(os.path.join(folder, archive), os.path.join(folder, "new.a"))
    lists = [npkar(folder, "t", "--json", archive), npkar(folder, "s", "new.a"), npkar(folder, "t", "--json", "new.a")]
    return not any(ran.returncode for ran in lists) and json.loads(lists[0].stdout)["index"]["symbols"] == json.loads(lists[2].stdout)["index"]["symbols"]


def compare(folder, archive):
    """What npkar and the audit say differently about an archive, and the faults that --check has found."""
    wrong = []
    faults = [text for _, _, text in ar_audit.audit(os.path.join(folder, archive))]
    ran = npkar(folder, "--check", "--json-diag", archive)
    report, misfit = fits(ran.stderr, "DiagnosticReportV1")
    if misfit:
        return [f"the report of --check: {misfit[0]}"], []
    said = [d["message"].removeprefix("--check found a fault: ") for d in report["diagnostics"]]
    if ran.returncode != (1 if said else 0) or ran.stdout or report["exitCode"] != ran.returncode:
        wrong.append(f"--check says {said} and ends with {ran.returncode}")
    kind = ar_audit.read(os.path.join(folder, archive), ar_audit.ignore).kind if not any("this is no archive" in text for text in faults) else None
    left = [text for text in faults if not known(text, [form for _, kinds, form in EXCEPT if kinds is None or kind in kinds])]
    if not said and left and not any("<ECSYMBOLS>" in text for text in left) and not (all(re.match(ABOUT_INDEX, text) for text in left) and index_is_new(folder, archive)):
        wrong.append(f"--check finds nothing, but there's {left}")
    # If the file of a thin archive has changed, its symbols may be others as well. Then the audit doesn't ask for them.
    changed = any("bytes, and the archive says" in text for text in said)
    left = [text for text in said if not known(text, MORE.values()) and not (changed and re.match(ABOUT_INDEX, text))]
    if left and all(re.match(ABOUT_INDEX, text) for text in left) and (has_damaged_object(folder, archive) or gnu_finds_it_too(folder, archive)):
        left = []
    if not faults and left:
        wrong.append(f"--check finds {left} where the audit finds nothing")

    ran = npkar(folder, "t", "--json", archive)
    if ran.returncode != 0:
        if ran.stdout or not said:
            wrong.append(f"t --json fails with {ran.stderr[:300]!r}, prints {ran.stdout[:100]!r}, and --check says {said}")
        return wrong, said
    listing, misfit = fits(ran.stdout, "ArchiveListingV1")
    if misfit:
        return [*wrong, f"t --json: {misfit[0]}"], said
    here = os.getcwd()
    os.chdir(folder)  # the paths in a list lead from here
    try:
        want = ar_audit.listing(archive)
    finally:
        os.chdir(here)
    # Where a name isn't as it should be, the audit has it as it stands there, and npkar makes something of it
    if listing != want and not any(re.search(READ_OTHERWISE, text) for text in faults):
        wrong.append(f"t --json has {json.dumps(listing)[:1500]}\n  instead of {json.dumps(want)[:1500]}")
    return wrong, said


# --- many ------------------------------------------------------------------------------------------------------------------


def good_archives(folder):
    """Those of the reference tools and with each planted fault of the audit."""
    wrong, found = [], 0
    archives = ar_audit.make_archives(folder)
    for name, (path, _) in archives.items():
        more, said = compare(folder, path.name)
        wrong += [f"{name}: {text}" for text in more]
    planted = [(name, *change) for _, name, changes in ar_audit.FAULTS for change in changes]
    for name, old, new in planted:
        good = archives[name][0].read_bytes()
        bad = (good[:old] + new + good[old + len(new):] if isinstance(old, int) else good.replace(old, new, 1) if isinstance(old, bytes) else old.sub(new, good, count=1))
        pathlib.Path(folder, "damaged.a").write_bytes(bad)
        more, said = compare(folder, "damaged.a")
        wrong += [f"{name} with {old} -> {new}: {text}" for text in more]
        found += bool(said)
    return wrong, len(archives), len(planted), found


def numbered(first, count):
    wrong, found = [], 0
    with tempfile.TemporaryDirectory(prefix="npkar-reports-") as folder:
        place = pathlib.Path(folder)
        (place / "sub").mkdir()
        (place / "one").write_bytes(b"1")
        (place / "two").write_bytes(objects.elf("foo"))
        (place / "sub/three").write_bytes(b"three")
        (place / "in.a").write_bytes(model.gnu([model.Member("a", b"xy"), model.Member("b.o", objects.elf("bar"), ["bar"])]))
        for number in range(first, first + count):
            dice = random.Random(number)
            data = malformed.good_archive(dice)
            (place / "x.a").write_bytes(malformed.damaged(dice, data) if dice.random() < 0.9 else data)
            more, said = compare(folder, "x.a")
            wrong += [f"reports.py 1 --from {number}: {text}" for text in more]
            found += bool(said)
    return wrong, found


def system_libraries():
    """The libraries of this machine, the small ones first, as many as there's time for."""
    found = {}
    for top in SYSTEM:
        for folder, _, names in os.walk(top):
            for path in (os.path.join(folder, name) for name in names if name.endswith(".a")):
                if os.path.isfile(path) and os.access(path, os.R_OK) and not os.path.islink(path):
                    with open(path, "rb") as file:
                        if file.read(8) in (model.MAGIC, model.THIN):
                            found[path] = os.path.getsize(path)
    chosen, total = [], 0
    for path, size in sorted(found.items(), key=lambda item: item[1]):
        total += size
        if total > MOST_BYTES:
            break
        chosen.append(path)
    return chosen


def of_the_system(paths):
    """What --check finds in libraries of this machine, but for that one has no index."""
    ran = npkar("/", "--check", "--json-diag", *paths)
    report, misfit = fits(ran.stderr, "DiagnosticReportV1")
    wrong = [f"the report about the system's libraries: {text}" for text in misfit[:1]]
    for d in [] if misfit else report["diagnostics"]:
        if "there's no index" not in d["message"]:
            wrong.append(f"{d.get('file')}: {d.get('member', '')} at {d.get('offset')}: {d['message']}")
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("count", nargs="?", type=int, default=2000)
    parser.add_argument("--from", dest="first", type=int, default=0)
    parser.add_argument("-j", type=int, default=min(os.cpu_count() or 2, 8))
    parser.add_argument("--without-system", action="store_true", help="leave out the libraries of the system")
    a = parser.parse_args()
    if a.first:
        wrong, _ = numbered(a.first, a.count)
        print("\n".join(wrong[:20]) or f"npkar and the audit agree on {a.count} archives")
        return 1 if wrong else 0
    with tempfile.TemporaryDirectory(prefix="npkar-reports-") as folder, concurrent.futures.ProcessPoolExecutor(a.j) as pool:
        tasks = [pool.submit(numbered, first, min(AT_ONCE, a.count - first)) for first in range(0, a.count, AT_ONCE)]
        wrong, archives, planted, found = good_archives(folder)
        libraries, faulty = [] if a.without_system else system_libraries(), 0
        for task in [pool.submit(of_the_system, libraries[at:at + AT_ONCE]) for at in range(0, len(libraries), AT_ONCE)]:
            wrong += task.result()
        if not libraries and not a.without_system:
            wrong.append("there are no libraries on this system")
        for task in tasks:
            more, some = task.result()
            wrong += more
            faulty += some
    if wrong:
        print("\n".join(wrong[:20]))
    print(f"{archives} archives of the reference tools, {planted} planted faults, {a.count} numbered archives and {len(libraries)} libraries of the system: "
          f"--check finds {found} of the planted faults and something in {faulty} of the numbered ones; {len(wrong)} times npkar and the audit don't agree")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
