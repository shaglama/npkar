#!/usr/bin/env python3
"""Gate `plan` (AT-04): the plan, the cases, the scripts and the other documents agree.

- Every package has its files for itself, a card, gates that exist, and only what's there before it.
  What's `done` has all of its files. Checkpoints cover all packages, and one that's `done` has only such.
- Every gate has a package that adds it. scripts/verify_all.sh has those of all packages that are done, and
  no others, and docs/TESTING.md and the workflow name them.
- No case is pending any more that belongs to a package that's done.
- Doc 02 §9 lists just the cases that GNU ar does otherwise. A case that a document names is there.
- The codes in doc 02 §10 are numbered without a gap, and each that the documents name is one of them.
- Links and paths in all documents lead somewhere, or a package is going to make them.
- The schema is one, and the example of a configuration fits it.

With --self-test it then plants a fault for each of these in a copy, and has to find it there.
"""
import collections
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests/cases"))
import harness  # noqa: E402
import run  # noqa: E402, F401

PLAN = ROOT / "roadmap/plan"
faults = []


def fault(where, what):
    faults.append(f"{where}: {what}")


def read(path):
    return (ROOT / path).read_text()


def tracked():
    """The files of the repository, also those that aren't committed yet."""
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [name for name in out.splitlines() if (ROOT / name).exists()]


FILES = tracked()
DOCS = [name for name in FILES if name.endswith(".md")]
WORK, CARDS = (next(PLAN.glob(f"{n}-*.md")).read_text() for n in ("05", "06"))
RULES = next(PLAN.glob("02-*.md")).read_text()


def rows(text, first):
    """The cells of the rows whose first cell begins with `first`."""
    for line in text.splitlines():
        if line.startswith("| ") and line[2:].lstrip("*`").startswith(first):
            yield [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def code(cell):
    return re.findall(r"`([^`]+)`", cell)


def expand(cell):
    """Names of packages or gates in a cell, `A`..`B` written out."""
    out = []
    for a, b in re.findall(r"`((?:WP|AT)-\d\d)`(?:(?:\.\.| to )`((?:WP|AT)-\d\d)`)?", cell):
        kind, low = a.split("-")
        out += [f"{kind}-{n:02}" for n in range(int(low), int((b or a).split("-")[1]) + 1)]
    return out


# --- packages and checkpoints -----------------------------------------------------------

packages = {}
for cells in rows(WORK.split("## 3. ")[1].split("## 4. ")[0], "WP-"):
    if len(cells) != 7:
        fault("doc 05 §3", f"a row with {len(cells)} cells: {cells[0]}")
        continue
    ports = re.fullmatch(r"`(.*) -> (.*)`", cells[4])
    take, give = ([p for p in side.split(", ") if p != "NONE"] for side in ports.groups()) if ports else ([], [])
    packages[code(cells[0])[0]] = dict(stage=int(cells[1]), done=code(cells[2]) == ["done"], state=code(cells[2]), files=code(cells[3]), take=take,
                                       give=give, after=expand(cells[5]), gates=expand(cells[6]))
if list(packages) != [f"WP-{n:02}" for n in range(len(packages))]:
    fault("doc 05 §3", f"the packages aren't numbered one by one: {list(packages)}")

owners, givers = {}, {}
for name, p in packages.items():
    if p["state"] not in (["done"], ["open"]):
        fault(name, f"its state is {p['state']}, and only done and open are known")
    for path in p["files"]:
        for other, owner in owners.items():
            nested = (other.endswith("/") and path.startswith(other)) or (path.endswith("/") and other.startswith(path))
            if path == other or (nested and "tests/cases/pending.txt" not in (path, other)):
                fault(name, f"{path} belongs to {owner} already")
        owners[path] = name
        if p["done"] and not (ROOT / path).exists():
            fault(name, f"it's done, but there's no {path}")
    for port in p["give"]:
        if port in givers:
            fault(name, f"{port} comes from {givers[port]} already")
        givers[port] = name


def before(name):
    """All packages that are done when `name` begins."""
    out, todo = set(), list(packages[name]["after"])
    while todo:
        n = todo.pop()
        if n not in out and n in packages:
            out.add(n)
            todo += packages[n]["after"]
    return out


for name, p in packages.items():
    for other in p["after"]:
        if other not in packages or other >= name:
            fault(name, f"it comes after {other}, which isn't before it")
        elif p["done"] and not packages[other]["done"]:
            fault(name, f"it's done, but {other} isn't")
    for port in p["take"]:
        if givers.get(port) not in before(name):
            fault(name, f"it takes {port}, but {givers.get(port, 'nobody')} isn't among those before it")

points = list(rows(WORK.split("## 2. ")[1].split("## 3. ")[0], "CP-"))
last = -1
for cells in points:
    end = int(expand(cells[1])[-1][3:])
    if end <= last:
        fault(cells[0], "it doesn't come after the one before it")
    if code(cells[3]) == ["done"] and not all(packages[f"WP-{n:02}"]["done"] for n in range(end + 1)):
        fault(cells[0], "it's done, but not all of its packages are")
    last = end
if last != len(packages) - 1:
    fault("doc 05 §2", "the last checkpoint isn't at the last package")
for what, number in (("Work Packages", len(packages)), ("Checkpoints", len(points)), ("Stages", max(p["stage"] for p in packages.values()))):
    if f"{number} {what}" not in WORK.splitlines()[0]:
        fault("doc 05", f"its title should say {number} {what}")

# --- cards ---------------------------------------------------------------------------------

cards = dict(re.findall(r"^### (WP-\d\d) — .*?\n(.*?)(?=^#|\Z)", CARDS, re.M | re.S))
if list(cards) != list(packages):
    fault("doc 06", f"cards and packages differ: {sorted(set(cards) ^ set(packages)) or 'in their order'}")
for name, text in cards.items():
    for part in ["**Do.**", "**Done when**"] + (["**Read.**"] if name != "WP-00" else []) + (["**As built.**"] if packages.get(name, {}).get("done") else []):
        if part not in text:
            fault(f"doc 06, {name}", f"there's no {part}")

# --- gates ---------------------------------------------------------------------------------

gates = {}
for cells in rows(WORK.split("## 4. ")[1].split("## 5. ")[0], "AT-"):
    names = code(cells[1])
    if " to " in cells[1]:
        stem = names[0].rstrip("0123456789")
        names = [f"{stem}{n}" for n in range(int(names[0][len(stem):]), int(names[1][len(stem):]) + 1)]
    gates[code(cells[0])[0]] = dict(names=names, by=code(cells[2])[0])
if list(gates) != [f"AT-{n:02}" for n in range(1, len(gates) + 1)] or f"{len(gates)} Gates" not in WORK.splitlines()[0]:
    fault("doc 05 §4", f"the gates aren't numbered one by one, or the title has another number than {len(gates)}")
for name, p in packages.items():
    for gate in p["gates"]:
        if gate not in gates:
            fault(name, f"there's no gate {gate}")
        elif gates[gate]["by"] > name:
            fault(name, f"{gate} is made later, by {gates[gate]['by']}")
for gate, g in gates.items():
    if gate not in packages.get(g["by"], {}).get("gates", []):
        fault(gate, f"{g['by']} is said to add it, but doesn't name it")

listed = subprocess.run(["bash", ROOT / "scripts/verify_all.sh", "--list"], capture_output=True, text=True).stdout.splitlines()
have = {line.split()[0]: line for line in listed}
due = {n: gate for gate, g in gates.items() for n in g["names"] if packages.get(g["by"], {}).get("done")}
for name in due.keys() - have.keys():
    fault("scripts/verify_all.sh", f"there's no gate {name}, though {gates[due[name]]['by']} is done")
for name, line in have.items():
    gate = next((gate for gate, g in gates.items() if name in g["names"]), None)
    if gate is None:
        fault("scripts/verify_all.sh", f"doc 05 §4 has no gate {name}")
    elif gate not in line:
        fault("scripts/verify_all.sh", f"{name} is {gate}, and the list doesn't say so")
    if f"`{name}`" not in read("docs/TESTING.md"):
        fault("docs/TESTING.md", f"it doesn't name the gate {name}")
workflow = read(".github/workflows/ci.yml")
for name in re.findall(r"--skip (\S+)", workflow):
    if name not in have:
        fault(".github/workflows/ci.yml", f"it leaves out {name}, which there isn't")
    if not re.search(rf"^#\s+{re.escape(name)}\b", workflow, re.M):
        fault(".github/workflows/ci.yml", f"its head doesn't say why {name} is left out")

pending = ROOT / "tests/cases/pending.txt"
if pending.exists():
    package = None
    for line in pending.read_text().splitlines():
        if m := re.match(r"# (WP-\d\d) — ", line):
            package = m[1]
        elif line and not line.startswith("#") and packages.get(package, {}).get("done", True):
            fault("tests/cases/pending.txt", f"{line} is below {package}, which is done")

# --- cases and codes ------------------------------------------------------------------------

table = {}
for cells in rows(RULES.split("## 9. ")[1].split("## 10. ")[0], "case:"):
    table[code(cells[0])[0].removeprefix("case:")] = cells[1]
marked = {name for name, (_, differs) in harness.CASES.items() if "gnu" in differs}
for name in sorted(marked - table.keys()):
    fault("doc 02 §9", f"GNU ar differs in the case {name}, and there's no row for it")
for name in sorted(table.keys() - marked):
    fault("doc 02 §9", f"there's a row for {name}, but no such case, or GNU ar doesn't differ there")
for name, letter in table.items():
    if letter not in "ABCD":
        fault("doc 02 §9", f"{name} has the reason {letter!r}")

codes = [code(cells[0])[0] for cells in rows(RULES.split("## 10. ")[1], "NPKAR-")]
by_kind = collections.defaultdict(list)
for c in codes:
    by_kind[c[:-4]].append(int(c[-3:]))
for kind, numbers in by_kind.items():
    if numbers != list(range(1, len(numbers) + 1)):
        fault("doc 02 §10", f"{kind} has the numbers {numbers}")

# --- all documents ----------------------------------------------------------------------------


def slugs(text):
    seen = collections.Counter()
    for heading in re.findall(r"^#+ (.*)$", re.sub(r"^```.*?^```$", "", text, flags=re.M | re.S), re.M):
        plain = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", heading)
        slug = re.sub(r"[^\w\- ]", "", plain.lower()).replace(" ", "-")
        yield slug if not seen[slug] else f"{slug}-{seen[slug]}"
        seen[slug] += 1


PATH = re.compile(r"(?:src|tests|scripts|docs|roadmap|\.github)/[\w./-]*")
number = len(harness.CASES)
SECTIONS = {path.name[:2]: re.findall(r"^#+ (\d+(?:\.\d+)?)\b", path.read_text(), re.M) for path in PLAN.glob("0*.md")}
for name in DOCS:
    text, folder = read(name), (ROOT / name).parent
    for link in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"https?:", link):
            continue
        path, _, anchor = link.partition("#")
        target = (folder / path).resolve() if path else ROOT / name
        if not target.exists():
            fault(name, f"the link {link} leads nowhere")
        elif anchor and anchor not in slugs(target.read_text()):
            fault(name, f"{link}: there's no such heading")
    for case in re.findall(r"case:(\w+)", text):
        if case not in harness.CASES:
            fault(name, f"there's no case {case}")
    for c in re.findall(r"NPKAR-[A-Z]+-\d{3}", text):
        if c not in codes:
            fault(name, f"doc 02 §10 has no {c}")
    for span in re.findall(r"`([^`\n]+)`", text):
        if "../" in span:
            continue  # another repository's
        for path in PATH.findall(span):
            path = path.rstrip(".")
            if (ROOT / path).exists() or any(path == o or (o.endswith("/") and path.startswith(o)) or (path.endswith("/") and o.startswith(path)) for o in owners):
                continue
            fault(name, f"there's no {path}, and no package makes it")
    for other, sections in re.findall(r"\bdoc (0\d)((?:,? (?:and )?§\d+(?:\.\d+)?)+)", text):
        for section in re.findall(r"§(\d+(?:\.\d+)?)", sections):
            if section not in SECTIONS.get(other, ()):
                fault(name, f"doc {other} has no §{section}")
    for said in re.findall(r"\b(\d+) cases\b", text):
        if int(said) > 100 and int(said) != number:
            fault(name, f"it says {said} cases, and there are {number}")

    for said in re.findall(r"\b(\d+) places where npkar will differ", text):
        if int(said) != len(marked):
            fault(name, f"it says {said} places, and there are {len(marked)}")

# --- the schema -----------------------------------------------------------------------------------

try:
    import jsonschema
except ImportError:
    jsonschema = None
schema = json.loads(read("roadmap/plan/npkar-contracts.schema.json"))
example = tomllib.loads(read("roadmap/plan/npkar-workspace.toml"))
pins = tomllib.loads(read("tests/tools.toml"))
config = example["workspace_config"]
if [config["toolchain"][k] for k in ("llvm", "z3", "nikos")] + [config["references"][k] for k in ("gnu_ar", "llvm_ar")] != \
        [pins[k]["version"] for k in ("llvm", "z3", "nikos", "gnu_ar", "llvm")]:
    fault("npkar-workspace.toml", "its versions aren't those of tests/tools.toml")
if jsonschema:
    checker = jsonschema.Draft202012Validator
    checker.check_schema(schema)
    for error in checker(schema).iter_errors(example):
        fault("npkar-workspace.toml", error.message)
elif os.environ.get("CI"):
    fault("jsonschema", "the package isn't there, and in CI it has to be")

# --- faults on purpose --------------------------------------------------------------------------------

D5, D6, D2 = ("roadmap/plan/" + n for n in ("05-MASTER-PARALLEL-EXECUTION-PLAN.md", "06-WORK-PACKAGE-CARDS.md", "02-COMMAND-LINE-AND-OPERATIONS-SPEC.md"))
# file, what's there, what's put in its place, and a word that the checker has to say about it
PLANTED = [
    (D5, "`src/list/clock.npk`, `src/io/environment.npk`", "`src/list/table.npk`, `src/io/environment.npk`", "belongs to WP-07"),
    (D5, "| `WP-34` | 7 | `open` |", "| `WP-34` | 7 | `done` |", "there's no tests/trophies/rung4_kernel.py"),
    (D5, "`PORT-01, PORT-03 -> PORT-05`", "`PORT-04, PORT-03 -> PORT-05`", "it takes PORT-04"),
    (D5, "| `WP-19` | `AT-10` |\n| `WP-21`", "| `WP-29` | `AT-10` |\n| `WP-21`", "which isn't before it"),
    (D5, "| the ladder; version 0.1.0 | `open` |", "| the ladder; version 0.1.0 | `done` |", "not all of its packages"),
    (D5, "36 Work Packages", "35 Work Packages", "36 Work Packages"),
    (D5, "| `AT-12` | `malformed` | `WP-10` |", "| `AT-12` | `malformed` | `WP-11` |", "is made later"),
    (D5, "| `AT-04` | `plan` |", "| `AT-04` | `plans` |", "no gate plans"),
    (D6, "### WP-13 — Mach-O", "### WP-31 — Mach-O", "WP-13"),
    (D6, "**Do.** Both widths and orders;", "Both widths and orders;", "there's no **Do.**"),
    (D2, "| `case:dash_alone` | B |", "| `case:dash_alone` | E |", "the reason 'E'"),
    (D2, "| `case:full_paths_are_read_again` | C |", "| `case:full_paths_with_P` | C |", "there's no row for it"),
    (D2, "| `NPKAR-ARC-009` | Error | contains itself |\n", "", "NPKAR-ARC"),
    (D2, "(`case:moving_to_the_end`)", "(`case:moving_to_the_moon`)", "no case moving_to_the_moon"),
    ("tests/cases/cases_command.py", '@case(differs={"gnu": "waits for a script, for ever"})', "@case()", "GNU ar doesn't differ there"),
    ("scripts/verify_all.sh", "|AT-01: ", "|AT-02: ", "seed is AT-01"),
    (".github/workflows/ci.yml", "--skip nikos", "--skip nikos --skip seed", "why seed is left out"),
    ("docs/TESTING.md", "| `seed` | AT-01 |", "| `sead` | AT-01 |", "doesn't name the gate seed"),
    ("docs/TESTING.md", "(#writing-a-case)", "(#writing-cases)", "no such heading"),
    ("README.md", "(docs/TESTING.md)", "(docs/TESTS.md)", "leads nowhere"),
    ("README.md", f"{number} cases: small jobs", f"{number - 1} cases: small jobs", f"it says {number - 1} cases"),
    (D2, "The letters are the reasons of doc 00 §2.", "The letters are the reasons of doc 00 §22.", "doc 00 has no §22"),
    ("AGENTS.md", "`scripts/build.sh` is", "`scripts/make.sh` is", "there's no scripts/make.sh"),
    ("tests/cases/pending.txt", "# WP-28 — ", "# WP-01 — ", "below WP-01, which is done"),
    ("tests/tools.toml", 'version = "2.46"', 'version = "2.47"', "its versions"),
]


def self_test():
    """The number of faults that weren't found."""
    missed = 0
    with tempfile.TemporaryDirectory(prefix="npkar-plan-") as folder:
        copy = pathlib.Path(folder)
        for name in FILES:
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, copy / name)
        subprocess.run(["git", "init", "-q"], cwd=copy, check=True)
        for name, there, instead, said in PLANTED:
            text = (copy / name).read_text()
            (copy / name).write_text(text.replace(there, instead))
            r = subprocess.run([sys.executable, copy / "tests/check_plan.py"], capture_output=True, text=True)
            if text.count(there) < 1 or r.returncode != 1 or said not in r.stdout:
                missed += 1
                print(f"planted in {name}, and not found: {instead!r}\n{r.stdout[-600:]}{r.stderr[-600:]}")
            (copy / name).write_text(text)
    return missed


print("\n".join(faults) or f"{len(packages)} packages, {len(gates)} gates, {len(points)} checkpoints, {len(table)} differences and {len(DOCS)} documents agree"
      + ("" if jsonschema else "; the schema wasn't tried, for want of the package jsonschema"))
if faults:
    sys.exit(1)
if "--self-test" in sys.argv:
    if self_test():
        sys.exit(1)
    print(f"each of {len(PLANTED)} planted faults is found")
