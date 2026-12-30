#!/usr/bin/env python3
"""Rung 1 (AT-22, plan doc 04 §9): npkar links from its own archives, and is the same program then.

Nitpick's runtime goes into an archive that npkar makes, and each linker makes npkar anew with it, and once with npkar's own object in an
archive too. ld.lld, which makes npkar in the first place, has to give the same bytes as without an archive. Then the new npkar makes the same
archives as the old one. The index of these has to have every name that nm finds in the two objects: a linker alone wouldn't miss one of a
thousand.
"""
import json
import pathlib
import subprocess
import tempfile

from tools import LLVM_BIN, NPKAR, ROOT, Desk, need, rung, shell


def climb():
    runtime = ROOT / ".nitpick/build/npkrt.o"
    built = pathlib.Path(NPKAR + ".o")
    need(built.exists() and runtime.exists(), f"{built} or {runtime} is missing: build npkar with scripts/build.sh")
    done = []
    with tempfile.TemporaryDirectory(prefix="npkar-rung1-") as name:
        desk = Desk(name)
        work = desk.folder / "work"
        work.mkdir()
        environment = desk.environment()
        shell(f"cp {built} npkar.o && cp {runtime} npkrt.o && $AR rc libnpkrt.a npkrt.o && $AR rc libnpkar.a npkar.o && $RANLIB libnpkar.a", work, environment)
        shell("$AR rc both.a npkar.o npkrt.o", work, environment)
        listed = [symbol["name"] for symbol in json.loads(shell("$AR t --json both.a", work, environment))["index"]["symbols"]]
        there = shell("nm -gjp --defined-only npkar.o npkrt.o | grep -v ':$' | grep .", work, environment).split()
        need(len(there) > 500 and listed == there, f"the index has {len(listed)} names, and nm finds {len(there)}: look at {sorted(set(listed) ^ set(there))[:5]}")
        shell(f"{LLVM_BIN}/ld.lld -static -o plain npkar.o npkrt.o && {LLVM_BIN}/ld.lld -static -o itself npkar.o libnpkrt.a", work, environment)
        need((work / "plain").read_bytes() == (work / "itself").read_bytes(), "ld.lld makes another npkar with its runtime from an archive")
        for linker in (LLVM_BIN / "ld.lld", "ld"):
            shell(f"{linker} -static -o new -u main -L. --start-group -lnpkar -lnpkrt --end-group", work, environment)
            shell("ln -sf new ar && ln -sf new newranlib && ./ar rc again.a npkar.o npkrt.o && ./newranlib again.a && $AR rc first.a npkar.o npkrt.o && cmp first.a again.a && ./ar --check again.a", work, environment)
            need(subprocess.run([work / "new", "t", "again.a"], cwd=work, capture_output=True, text=True).stdout == "npkar.o\nnpkrt.o\n", f"what {linker} made of npkar lists something else")
            done.append(pathlib.Path(linker).name)
        desk.nobody_else()
    return f"npkar is the same program with its runtime from its own archive, and made by {' and '.join(done)} from two archives it makes the same archives again"


if __name__ == "__main__":
    rung(climb)
