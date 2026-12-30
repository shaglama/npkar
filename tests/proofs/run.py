#!/usr/bin/env python3
"""Gate `proofs` (AT-08, plan doc 04 §8): what src/contracts/ar_spec.npk and
src/layout/sizes.npk promise holds for every number.

    run.py [--no-changes]

The pinned compiler writes down for each function what has to hold: each `ensures` where the function
ends, each `requires` where it's called, and that nothing overflows, is divided by zero or shifted too far.
The pinned Z3 looks for numbers for which it doesn't hold; `unsat` says that there are none. The same is
done with tests/proofs/lemmas.npk, which has what follows from these.

Then each promise and each step of the arithmetic is changed, one at a time, and the proof has to fail with
an example. One that still went through would prove nothing.

Z3 is the program that the variable Z3 names, or build/venv/bin/z3, which comes with
`python3 -m venv build/venv && build/venv/bin/pip install --require-hashes -r .github/ci/requirements.txt`.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC, SIZES, LEMMAS = "src/contracts/ar_spec.npk", "src/layout/sizes.npk", "tests/proofs/lemmas.npk"
Z3 = pathlib.Path(os.environ.get("Z3", ROOT / "build/venv/bin/z3"))

# function, what's there, what's put in its place: once each
CHANGES = [
    ("digits_of", "result != 6i64 || (old(n) >= 100000i64 &&", "result != 6i64 || (old(n) > 100000i64 &&"),
    ("digits_of", "result != 10i64 || (old(n) >= 1000000000i64 && old(n) < 10000000000i64)", "result != 10i64 || (old(n) >= 1000000000i64 && old(n) < 9999999999i64)"),
    ("digits_of", "if (n < 1000000i64)       { pass 6i64; }", "if (n <= 1000000i64)      { pass 6i64; }"),
    ("digits_of", "pass 13i64;", "pass 12i64;"),
    ("octal_digits_of", "(result == 9i64) == (old(n) > MODE_MAX)", "(result == 9i64) == (old(n) >= MODE_MAX)"),
    ("octal_digits_of", "if (n < 4096i64)     { pass 4i64; }", "if (n < 4095i64)     { pass 4i64; }"),
    ("fits_field", "old(width) == 6i64 && old(n) < 1000000i64", "old(width) == 6i64 && old(n) < 999999i64"),
    ("fits_field", "<= width", "< width"),
    ("fits_field", "if (n < 0i64) { pass false; }", "if (n < 0i64) { pass true; }"),
    ("align_up", "result < old(n) + old(to)", "result < old(n) + old(to) - 1i64"),
    ("align_up", "(n + (to - 1i64))", "(n + to)"),
    ("align_up", "n <= PLACE_MAX", "n <= 9223372036854775807i64"),
    ("align_up", ") * to;", ") * 2i64;"),
    ("padded_len", "result <= old(n) + 1i64", "result <= old(n)"),
    ("padded_len", "pass n + (n % 2i64);", "pass n + 1i64;"),
    ("padded_len", "n <= PLACE_MAX", "n <= 9223372036854775807i64"),
    ("place_after", "+ old(stored_len) + 1i64", "+ old(stored_len)"),
    ("place_after", "+ (raw padded_len(stored_len))", "+ stored_len"),
    ("place_after", "stored_len >= 0i64 && ", ""),
    ("index_len", "(result >= 4i64 + (4i64 * old(symbols))", "(result >= 5i64 + (4i64 * old(symbols))"),
    ("index_len", "result <= 9i64 + (8i64 * old(symbols))", "result <= 8i64 + (8i64 * old(symbols))"),
    ("index_len", "is (wide) : 8i64 : 4i64", "is (wide) : 8i64 : 8i64"),
    ("index_len", "symbols <= COUNT_MAX", "symbols <= PLACE_MAX"),
    ("index_byte", "i < bytes", "i <= bytes"),
    ("index_byte", "(bytes - 1i64) - i", "(bytes - 2i64) - i"),
    ("front_len", "result <= old(name_len) + 7i64", "result <= old(name_len) + 6i64"),
    ("front_len", "- begins);", "- at);"),
    ("front_len", "at + HEADER_LEN + name_len", "at + name_len"),
    ("bsd_index_len", "MAGIC_LEN + HEADER_LEN + BSD_NAME_LEN +", "HEADER_LEN + BSD_NAME_LEN +"),
    ("bsd_index_len", "BSD_NAME_LEN + 23i64 +", "BSD_NAME_LEN + 22i64 +"),
    ("bsd_index_len", "(2i64 * number * symbols)", "(number * symbols)"),
    ("bsd_index_len", "is (wide) : 8i64 : 4i64", "4i64"),
    ("second_index_len", "(2i64 * symbols)", "(4i64 * symbols)"),
    ("second_index_len", "result <= 9i64 +", "result <= 8i64 +"),
    ("third_index_len", "(2i64 * symbols)", "(4i64 * symbols)"),
    ("third_index_len", "result <= 5i64 +", "result <= 4i64 +"),
    ("names_in_front_keep_their_places", "next % 8i64", "next % 16i64"),
    ("digits_are_read_as_written", "n <= DATE_MAX", "n <= DATE_MAX + 1i64"),
    ("digits_are_read_as_written", "int64:x7 = x6 / 10i64;", "int64:x7 = x6 / 100i64;"),
    ("limits_are_those_of_fields", "n <= OWNER_MAX", "n < OWNER_MAX"),
    ("wide_index_is_longer", "(raw index_len(symbols, names_len, true)) >", "(raw index_len(symbols, names_len, false)) >"),
    ("places_go_up", "(header % 2i64) == 0i64", "(header % 2i64) == 1i64"),
    ("places_go_up", "next > header &&", "next > header + 61i64 &&"),
    ("room_for_all", "* 100000000i64", "* 1000000000i64"),
]


def functions():
    """For each function that promises something: its file, and in how many places it ends."""
    out = {}
    for path in (SPEC, SIZES, LEMMAS):
        # one that stands in a single line promises nothing
        for name, body in re.findall(r"^pub func:(\w+) = [^\n]*(?<!\};)\n(.*?)^\};", (ROOT / path).read_text(), re.M | re.S):
            if "ensures" in body or "requires" in body:
                out[name] = (path, len(re.findall(r"\bpass\b", body)) if "ensures" in body else 0)
    return out


def decide(root, out, wanted):
    """What Z3 says of each statement about the functions: {function: [(kind, place, answer)]}. What's assumed at a
    function's entry isn't among them: it's asked wherever the function is called."""
    options = tomllib.loads((ROOT / ".nitpick/nitpick.toml").read_text())["verify"]["z3-options"]
    r = subprocess.run([ROOT / ".nitpick/build/npkc", root / LEMMAS, "-o", out / "x.ll", "--obligations", out / "o", "--extra-picky=no-wildx"],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"npkc ended with {r.returncode}: {(r.stdout + r.stderr)[-900:]}")
    # `; o3 ensures DIGEST 12:5` for each question, and the row says whether it's asked or assumed
    said = {}
    for line in (out / "o/index.txt").read_text().splitlines():
        number, name = line.split("\t")[:2]
        name = name.strip('@"').split(".")[-1]
        if name not in wanted:
            continue
        file = out / "o" / f"{number}.smt2"
        asked = [(kind, place) for kind, place, more in re.findall(r"(?m)^; o\d+ (\S+) \S+ (\S+)(.*)$", file.read_text()) if "checker" not in more]
        answers = subprocess.run([Z3, *options, "-smt2", file], capture_output=True, text=True, env={}, timeout=100).stdout.split()
        if len(answers) != len(asked):
            sys.exit(f"{name}: {len(asked)} questions, and Z3 gave {answers[:5]}")
        # its own `requires` stands at the beginning of a line, and those of what it calls don't
        said[name] = [(kind, place, answer) for (kind, place), answer in zip(asked, answers) if not (kind == "requires" and place.endswith(":1"))]
    return said


def about(root):
    known = functions()
    return {name: (*known[name], (root / known[name][0]).read_text().split(f"func:{name} = ")[1].split("\n};\n")[0]) for name in known}


def depth(name):
    """0 for a function that calls none of the others, else one more than the deepest that it calls."""
    known = about(ROOT)
    called = [other for other in known if f"raw {other}(" in known[name][2]]
    return max((depth(other) + 1 for other in called), default=0)


def refused(changes):
    """Those of the changes, one for each function at most, that Z3 doesn't refuse with an example."""
    with tempfile.TemporaryDirectory(prefix="npkar-proofs-") as folder:
        copy = pathlib.Path(folder)
        for file in (SPEC, SIZES, LEMMAS):
            (copy / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / file, copy / file)
        known = functions()
        for name, there, instead in changes:
            path = copy / known[name][0]
            text = path.read_text()
            start = text.index(f"func:{name} = ")
            end = text.index("\n};\n", start)
            if text[start:end].count(there) != 1:
                return [f"{name}: {there!r} is there {text[start:end].count(there)} times"]
            path.write_text(text[:start] + text[start:end].replace(there, instead) + text[end:])
        said = decide(copy, copy, about(copy))
        # A `requires` that's too weak shows in the function itself. One of a lemma's may show there only.
        return [f"{name}: {there!r} as {instead!r} isn't refused: {said[name]}" for name, there, instead in changes if "sat" not in [a for _, _, a in said[name]]]


def main():
    if not Z3.exists():
        sys.exit(f"there's no {Z3}; the head of tests/proofs/run.py says how to get it")
    version = tomllib.loads((ROOT / "tests/tools.toml").read_text())["z3"]["version"]
    got = subprocess.run([Z3, "--version"], capture_output=True, text=True).stdout
    if f" {version} " not in got:
        sys.exit(f"{Z3} is {got.strip()}, and {version} is pinned")

    # One compile can hold a change in each of several functions, but not in one and in what it calls: a promise that
    # contradicts itself would prove everything about the caller.
    turns, seen = {}, {}
    for change in CHANGES if "--no-changes" not in sys.argv else []:
        seen[change[0]] = seen.get(change[0], -1) + 1
        turns.setdefault((depth(change[0]), seen[change[0]]), []).append(change)
    with tempfile.TemporaryDirectory(prefix="npkar-proofs-") as folder, ThreadPoolExecutor(4) as pool:
        whole = pool.submit(decide, ROOT, pathlib.Path(folder), about(ROOT))
        missed = sum(pool.map(refused, turns.values()), [])
        said = whole.result()
    wrong = [f"{name}, {kind} at {place}: {answer}" for name, rows in said.items() for kind, place, answer in rows if answer != "unsat"]
    for name, (_, ends) in functions().items():
        promised = sum(kind == "ensures" for kind, _, _ in said.get(name, []))
        if promised < ends:
            wrong.append(f"{name} ends in {ends} places, and {promised} promises were decided")
    unchanged = functions().keys() - {name for name, _, _ in CHANGES}
    if unchanged:
        wrong.append(f"no change is tried in {', '.join(sorted(unchanged))}")
    if wrong or missed:
        print("\n".join(wrong + missed))
        return 1
    print(f"Z3 proves {sum(map(len, said.values()))} statements about {len(said)} functions, and refuses each of {len(CHANGES)} changes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
