#!/usr/bin/env python3
"""Gate `contracts` (AT-05): src/contracts is what the plan and the system's headers say.

    check.py [--self-test]

- contracts.npk, built at -O0 and at -O2, tries the arithmetic at its limits.
- What it prints of the catalog is the table of doc 02 §10: codes, severities, texts and exit codes.
  The names of kinds and severities are those of the schema.
- The constants of formats.npk and ar_spec.npk are those of /usr/include/ar.h and /usr/include/elf.h.

With --self-test it then plants faults in a copy, and has to find each.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[2]
RULES = "roadmap/plan/02-COMMAND-LINE-AND-OPERATIONS-SPEC.md"
SCHEMA = "roadmap/plan/npkar-contracts.schema.json"
faults = []

# What a constant is called in C, or how it's made there. AR: ar.h, the others elf.h.
IN_C = {
    "MAGIC_LEN": "SARMAG", "HEADER_LEN": "sizeof(struct ar_hdr)",
    **{f"{name}_AT": f"offsetof(struct ar_hdr, {field})" for name, field in (
        ("NAME", "ar_name"), ("DATE", "ar_date"), ("OWNER", "ar_uid"), ("GROUP", "ar_gid"), ("MODE", "ar_mode"), ("SIZE", "ar_size"), ("END", "ar_fmag"))},
    **{f"{name}_WIDTH": f"sizeof(((struct ar_hdr *)0)->{field})" for name, field in (
        ("NAME", "ar_name"), ("DATE", "ar_date"), ("OWNER", "ar_uid"), ("GROUP", "ar_gid"), ("MODE", "ar_mode"), ("SIZE", "ar_size"))},
    "EHDR32": "sizeof(Elf32_Ehdr)", "EHDR64": "sizeof(Elf64_Ehdr)", "SHDR32": "sizeof(Elf32_Shdr)",
    "SHDR64": "sizeof(Elf64_Shdr)", "SYM32": "sizeof(Elf32_Sym)", "SYM64": "sizeof(Elf64_Sym)",
    "MAGIC": "ARMAG", "HEADER_END": "ARFMAG", "ELFMAG": "ELFMAG",
    **{name: name for name in ("EI_CLASS", "EI_DATA", "ELFCLASS32", "ELFCLASS64", "ELFDATA2LSB", "ELFDATA2MSB", "EI_VERSION", "EV_CURRENT", "ET_REL", "ET_CORE",
                               "SHT_PROGBITS", "SHT_SYMTAB", "SHT_STRTAB", "SHT_NOBITS", "SHF_COMPRESSED", "SHN_UNDEF", "SHN_XINDEX", "SHN_COMMON",
                               "STB_GLOBAL", "STB_WEAK", "STB_GNU_UNIQUE")},
}


def fault(what):
    faults.append(what)


def constants(text):
    """Names and values of the constants in a source file."""
    out = {}
    for kind, name, value in re.findall(r"^pub fixed (\w+):(\w+)\s*=\s*(.+?);", text, re.M):
        value = value.strip()
        if kind == "string":
            out[name] = json.loads(value.replace("\\x7F", "\\u007f"))
        elif m := re.fullmatch(r"(-?\d+)i(?:32|64)", value):
            out[name] = int(m[1])
        elif m := re.fullmatch(r"([0-9A-F]+)hexi64", value):
            out[name] = int(m[1], 16)
    return out


def check_headers(folder):
    ours = {}
    for name in ("ar_spec", "formats"):
        ours |= constants((ROOT / f"src/contracts/{name}.npk").read_text())
    lines = []
    for name, c in IN_C.items():
        if name not in ours:
            fault(f"there's no constant {name}")
        elif isinstance(ours[name], str):
            lines.append(f'if (strcmp({c}, {json.dumps(ours[name]).replace(chr(92) + "u007f", chr(92) + "177")}) != 0) printf("{name} is {c} in the header\\n");')
        else:
            lines.append(f'if ((long long)({c}) != {ours[name]}LL) printf("{name} is {ours[name]}, and in the header %lld\\n", (long long)({c}));')
    source = folder / "headers.c"
    source.write_text("#include <ar.h>\n#include <elf.h>\n#include <stddef.h>\n#include <stdio.h>\n#include <string.h>\nint main(void) {\n"
                      + "\n".join(lines) + "\nreturn 0; }\n")
    r = subprocess.run(["gcc", "-o", folder / "headers", source], capture_output=True, text=True)
    if r.returncode:
        fault(f"the headers can't be asked: {r.stderr[-500:]}")
        return 0
    for line in subprocess.run([folder / "headers"], capture_output=True, text=True).stdout.splitlines():
        fault(line)
    return len(lines)


def run_program(folder, level):
    program = folder / f"contracts{level}"
    r = subprocess.run([ROOT / "scripts/build.sh", level, "tests/contracts/contracts.npk", program], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        return f"contracts.npk can't be built at {level}: {(r.stdout + r.stderr)[-800:]}", ""
    r = subprocess.run([program], capture_output=True, text=True)
    return (f"contracts.npk built at {level} exits {r.returncode}" if r.returncode else ""), r.stdout


def check_catalog(printed):
    text = (ROOT / RULES).read_text().split("## 10. ")[1]
    plan = {}
    for code, severity, said in re.findall(r"^\| `(NPKAR-[A-Z]+-\d+)` \| (\w+) \| (.*) \|$", text, re.M):
        said = said[3:-3] if said.startswith("`` ") else said.replace("`", "")
        plan[code] = (severity, re.sub(r" \([^)]*\)$", "", said))
    ours = {}
    for line in printed.splitlines():
        if line.startswith("code|"):
            _, code, severity, exit_code, said = line.split("|", 4)
            ours[code] = (severity, said)
            want = 3 if code == "NPKAR-GEN-001" else {"Note": 0, "Warning": 0, "Error": 1, "Fatal": 2}[severity]
            if int(exit_code) != want:
                fault(f"{code} gives the exit code {exit_code}, and should give {want}")
    for code in sorted(plan.keys() | ours.keys()):
        if plan.get(code) != ours.get(code):
            fault(f"{code} is {ours.get(code)}, and in doc 02 §10 {plan.get(code)}")
    schema = json.loads((ROOT / SCHEMA).read_text())["$defs"]
    kinds = [line[5:] for line in printed.splitlines() if line.startswith("kind|")]
    if kinds != schema["ArchiveKind"]["enum"]:
        fault(f"the kinds are {kinds}, and in the schema {schema['ArchiveKind']['enum']}")
    if {s for s, _ in ours.values()} - set(schema["Severity"]["enum"]):
        fault("a severity isn't in the schema")
    pattern = schema["DiagnosticReportV1"]["properties"]["diagnostics"]["items"]["properties"]["code"]["pattern"]
    for code in ours:
        if not re.search(pattern, code):
            fault(f"{code} isn't a code by the schema")
    return len(ours)


# file, what's there, what's put in its place, and what has to be said about it. 93 is a promise that's broken: the
# function itself notices.
PLANTED = [
    ("src/contracts/ar_spec.npk", "OWNER_WIDTH = 6i64", "OWNER_WIDTH = 7i64", "OWNER_WIDTH is 7"),
    ("src/contracts/ar_spec.npk", "if (n < 1000000i64)       { pass 6i64; }", "if (n <= 1000000i64)      { pass 6i64; }", "exits 93"),
    ("src/contracts/ar_spec.npk", "if (n < 32768i64)    { pass 5i64; }", "if (n < 32767i64)    { pass 5i64; }", "exits 93"),
    ("src/contracts/ar_spec.npk", "pub fixed int64:DATE_MIN    = -99999999999i64;", "pub fixed int64:DATE_MIN    = -999999999999i64;", "exits 3"),
    ("src/contracts/ar_spec.npk", "pass header + HEADER_LEN + (raw padded_len(stored_len));", "pass header + HEADER_LEN + stored_len;", "exits 93"),
    ("src/contracts/ar_spec.npk", "is (wide) : 8i64 : 4i64", "is (wide) : 4i64 : 4i64", "exits 93"),
    ("src/contracts/session.npk", "thin: false,", "thin: true,", "exits 6"),
    ("src/contracts/diag_catalog.npk", "if (a == EXIT_INPUT || b == EXIT_INPUT)   { pass EXIT_INPUT; }\n", "", "exits 7"),
    ("src/contracts/formats.npk", 'MAGIC      = "!<arch>\\n"', 'MAGIC      = "!<Arch>\\n"', "MAGIC is ARMAG"),
    ("src/contracts/formats.npk", "SHF_COMPRESSED = 2048i64", "SHF_COMPRESSED = 1024i64", "SHF_COMPRESSED is 1024"),
    ("src/contracts/diag_catalog.npk", 'pass "contains itself";', 'pass "holds itself";', "NPKAR-ARC-009 is"),
    ("src/contracts/diag_catalog.npk", "code == ARC_NO_MEMBER || ", "", "NPKAR-ARC-005 is"),
    ("src/contracts/ar_spec.npk", 'pass "Darwin";', 'pass "MacOS";', "the kinds are"),
]


def self_test():
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "src", "tests/contracts", "tests/tools.toml", "scripts", RULES, SCHEMA],
                           cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()

    def one(planted):
        name, there, instead, said = planted
        with tempfile.TemporaryDirectory(prefix="npkar-contracts-") as folder:
            copy = pathlib.Path(folder)
            for file in names:
                (copy / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / file, copy / file)
            os.symlink(ROOT / ".nitpick", copy / ".nitpick")
            text = (copy / name).read_text()
            (copy / name).write_text(text.replace(there, instead))
            r = subprocess.run([sys.executable, copy / "tests/contracts/check.py"], capture_output=True, text=True)
            if text.count(there) != 1 or r.returncode != 1 or said not in r.stdout:
                return f"planted in {name}, and not found: {instead!r} (there {text.count(there)} times)\n{r.stdout[-400:]}{r.stderr[-400:]}"
        return ""

    with ThreadPoolExecutor(4) as pool:
        return [missed for missed in pool.map(one, PLANTED) if missed]


def main():
    with tempfile.TemporaryDirectory(prefix="npkar-contracts-") as folder:
        folder = pathlib.Path(folder)
        with ThreadPoolExecutor(3) as pool:
            headers = pool.submit(check_headers, folder)
            built = list(pool.map(lambda level: run_program(folder, level), ("-O0", "-O2")))
        for wrong, _ in built:
            if wrong:
                fault(wrong)
        if built[0][1] != built[1][1]:
            fault("contracts.npk prints something else at -O2 than at -O0")
        codes = check_catalog(built[0][1]) if not built[0][0] else 0
    if faults:
        print("\n".join(faults))
        return 1
    print(f"{headers.result()} constants and {codes} messages are as they should be")
    if "--self-test" in sys.argv:
        missed = self_test()
        print("\n".join(missed) or f"each of {len(PLANTED)} planted faults is found")
        return 1 if missed else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
