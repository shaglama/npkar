#!/usr/bin/env python3
"""Gate `nikos` (AT-02, plan doc 04 §8): no number that it's meant for makes the arithmetic of
src/contracts/ar_spec.npk stop.

    at02_nikos.py [--self-test]

NIKOS looks at the seed's `any_number_holds`, which uses the arithmetic with numbers of which NIKOS knows only
their range. (`seed_checks_hold` tries numbers at the limits. There it's asked for faults that nothing guards;
that no trap is reached, the seed shows by running, AT-01.) If NIKOS isn't there, the gate fails: not run is
not passed. The report is build/nikos-report.txt.

Asking NIKOS for overflow or division by zero isn't enough. The compiler guards each such place itself, and the
program stops there with a trap. For NIKOS that's a program without a fault, whatever the numbers are. So
each trap becomes an assertion that fails, and NIKOS has to show that none can be reached: neither for an
overflow, a division by zero, a shift too far or a place outside of an array, nor for a `requires` that doesn't
hold. What an `ensures` says relates two unknown numbers, which is beyond NIKOS; Z3 decides those (AT-08).

With --self-test it then plants faults in a copy, and has to find each.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC, SEED = "src/contracts/ar_spec.npk", "tests/seed/seed.npk"
ENSURES_VIOLATED = "-4113"  # .nitpick/meta/specs/VERIFICATION_REFERENCE.md §3


def tool(folder, name, version):
    """A program of the pinned version."""
    path = pathlib.Path(folder or "/nowhere") / name
    if not path.exists():
        sys.exit(f"there's no {path}")
    said = subprocess.run([path.with_name("ikos") if name.startswith("ikos") else path, "--version"], capture_output=True, text=True).stdout
    if version not in said:
        sys.exit(f"{path} is {said.splitlines()[:1]}, and {version} is pinned")
    return path


def run(*words, **how):
    r = subprocess.run([str(w) for w in words], capture_output=True, text=True, **how)
    if r.returncode:
        sys.exit(f"{' '.join(str(w) for w in words[:3])} failed:\n{(r.stdout + r.stderr)[-1500:]}")
    return r.stdout


def traps_as_assertions(ir):
    """LLVM's text form of the program, with an assertion that fails at each trap, and with overflow worked out
    in wider numbers, since NIKOS doesn't look into LLVM's own functions for it."""
    how = {"sadd": ("sext", "add"), "ssub": ("sext", "sub"), "smul": ("sext", "mul"), "uadd": ("zext", "add"), "usub": ("zext", "sub"), "umul": ("zext", "mul")}
    used = sorted(set(re.findall(r"call \{ i(\d+), i1 \} @llvm\.(\w+)\.with\.overflow", ir)))
    ir = re.sub(r"^declare \{ i\d+, i1 \} @llvm\.\w+\.with\.overflow.*\n", "", ir, flags=re.M)
    ir = re.sub(r"@llvm\.(\w+)\.with\.overflow\.i(\d+)", r"@wide_\1_\2", ir)
    for bits, op in used:
        n = int(bits)
        extend, work = how[op]
        high, low = (2 ** (n - 1) - 1, -(2 ** (n - 1))) if op[0] == "s" else (2 ** n - 1, 0)
        ir += f"""
define internal {{ i{n}, i1 }} @wide_{op}_{n}(i{n} %a, i{n} %b) alwaysinline {{
  %x = {extend} i{n} %a to i{2 * n + 2}
  %y = {extend} i{n} %b to i{2 * n + 2}
  %all = {work} i{2 * n + 2} %x, %y
  %part = trunc i{2 * n + 2} %all to i{n}
  %one = insertvalue {{ i{n}, i1 }} undef, i{n} %part, 0
  %both = insertvalue {{ i{n}, i1 }} %one, i1 0, 1
  %high = icmp sgt i{2 * n + 2} %all, {high}
  br i1 %high, label %over, label %next
next:
  %low = icmp slt i{2 * n + 2} %all, {low}
  br i1 %low, label %over, label %fine
over:
  call void @__ikos_assert(i32 0)
  unreachable
fine:
  ret {{ i{n}, i1 }} %both
}}
"""
    # The named limits are constants, and NIKOS should see their values.
    ir = re.sub(r'^(@"npk\.\w+\.\w+" = )constant (i\d+ -?\d+)$', r"\1internal constant \2", ir, flags=re.M)
    sites = 0

    def assertion(m):
        nonlocal sites
        if ENSURES_VIOLATED in m[1]:
            return m[0]
        sites += 1
        return "  call void @__ikos_assert(i32 0)\n" + m[0]

    ir = re.sub(r"^  call void @npk_trap\(i32 ([^)]*)\)", assertion, ir, flags=re.M)
    return ir + "\ndeclare void @__ikos_assert(i32)\n", sites


def analyse(root, folder):
    """What NIKOS finds in the seed of a checkout: a list of its lines, how many traps there are, and the report."""
    pins = (ROOT / "tests/tools.toml").read_text()
    pin = lambda name: re.search(rf'^\[{name}\]\nversion = "([^"]+)"', pins, re.M)[1]
    llvm = lambda name: tool(os.environ.get("LLVM_BIN"), name, pin("llvm"))
    nikos = lambda name: tool(os.environ.get("NIKOS_BIN"), name, pin("nikos"))
    run(root / "scripts/build.sh", "-O0", SEED, folder / "seed", cwd=root)
    ir, sites = traps_as_assertions((folder / "seed.ll").read_text())
    (folder / "traps.ll").write_text(ir)
    run(llvm("opt"), "-S", "-passes=always-inline,function(sroa,instsimplify,jump-threading,sroa,instsimplify,dce)", folder / "traps.ll", "-o", folder / "plain.ll")
    found, report = [], ""
    for source, checks, entries in (("seed", ("boa", "dbz", "nullity", "sio", "shc"), ("seed_checks_hold", "any_number_holds")),
                                    ("plain", ("prover",), ("any_number_holds",))):
        run(llvm("llvm-as"), folder / f"{source}.ll", "-o", folder / f"{source}.bc")
        run(nikos("ikos-pp"), folder / f"{source}.bc", "-o", folder / f"{source}.pp.bc")
        run(nikos("ikos-analyzer"), "-allow-dbg-mismatch", *[f"-a={c}" for c in checks],
            "--entry-points=" + ",".join(f"npk.seed.{e}" for e in entries), "-o", folder / f"{source}.db", folder / f"{source}.pp.bc")
        said = run(nikos("ikos-report"), "-s", "full", folder / f"{source}.db")
        report += f"=== {', '.join(checks)} ===\n{said}\n"
        if not all(re.search(rf"^Total number of {what}\s*: 0$", said, re.M) for what in ("definite unsafe checks", "warnings")):
            lines = said.splitlines()
            found += [f"{lines[i - 1].removeprefix('?: ')} {line.lstrip('?: ')}" for i, line in enumerate(lines) if re.search(r": (error|warning): ", line)] or ["it's not safe"]
    return found, sites, report


# file, what's there, what's put in its place
PLANTED = [
    (SEED, "n > PLACE_MAX / 2i64 || ", ""),
    (SEED, "raw digit_at(n, 12i64)", "raw digit_at(n, 13i64)"),
    (SPEC, "COUNT_MAX   = 1000000000000i64", "COUNT_MAX   = 4000000000000000000i64"),
    (SPEC, "PLACE_MAX   = 4000000000000000000i64", "PLACE_MAX   = 9000000000000000000i64"),
    (SPEC, "int64:shift = 8i64 * (3i64 - i);", "int64:shift = 24i64 * (3i64 - i);"),
    (SPEC, "int64:shift = 8i64 * (3i64 - i);", "int64:shift = 8i64 * (2i64 - i);"),
    (SPEC, ") / to) * to;", ") / (to - 1i64)) * to;"),
    (SPEC, "if (n < 0i64) { pass false; }\n    pass (raw digits_of", "pass (raw digits_of"),
]


def self_test():
    def one(planted):
        name, there, instead = planted
        with tempfile.TemporaryDirectory(prefix="npkar-nikos-") as folder:
            copy = pathlib.Path(folder)
            for file in (SPEC, SEED, "scripts/build.sh", "scripts/pins.sh", "tests/tools.toml"):
                (copy / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / file, copy / file)
            os.symlink(ROOT / ".nitpick", copy / ".nitpick")
            text = (copy / name).read_text()
            (copy / name).write_text(text.replace(there, instead))
            (copy / "out").mkdir()
            found = analyse(copy, copy / "out")[0]
            return "" if found and text.count(there) == 1 else f"planted in {name}, and not found: {instead!r} (there {text.count(there)} times)"

    with ThreadPoolExecutor(4) as pool:
        return [missed for missed in pool.map(one, PLANTED) if missed]


def main():
    with tempfile.TemporaryDirectory(prefix="npkar-nikos-") as folder:
        found, sites, report = analyse(ROOT, pathlib.Path(folder))
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "build/nikos-report.txt").write_text(report)
    if found:
        print("\n".join(found) + "\nbuild/nikos-report.txt has all of it")
        return 1
    print(f"AT-02: none of the traps that the compiler put into the arithmetic can be reached ({sites} in the seed)")
    if "--self-test" in sys.argv:
        missed = self_test()
        print("\n".join(missed) or f"each of {len(PLANTED)} planted faults is found")
        return 1 if missed else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
