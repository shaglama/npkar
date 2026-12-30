#!/usr/bin/env python3
"""Gate `planted` (AT-09, plan doc 04 §8): the tests find mistakes that somebody could make in npkar.

    planted.py [--some] [-j N] [WORD or NUMBER...]

Puts one fault at a time into a copy of the source, builds npkar there, and runs the gate that should find
it. With words, only faults in files that have one in their name; with numbers, only these. `--some` takes
every so many-th, some twenty in all, for CI.

Each package of the plan adds the faults that its own code could have. The gates `units`, `contracts`, `nikos` and
`proofs` bring their own.
"""
import argparse
import concurrent.futures
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOME = 20
GATES = {
    "cases": [sys.executable, "tests/cases/run.py", "--pending", "tests/cases/pending.txt", "-j", "4"],
    "thin": [sys.executable, "tests/thin/run.py"],
}

# the gate that has to find it, the file below src/, what's there, what's put in its place
FAULTS = [
    # WP-03
    ("cases", "driver/cli.npk", "if (s.opts.operation != Operation.Nothing) { pass raw say(s, CLI_TWO, NO_NAME, \"\"); }", ""),
    ("cases", "driver/cli.npk", "if (s.opts.archive.i == 0i64) { pass raw say(s, CLI_NO_ARCHIVE, NO_NAME, \"\"); }", ""),
    ("cases", "driver/messages.npk", "s.exit_code = raw worse_exit(s.exit_code, raw diag_exit(d.code));", ""),
    ("cases", "driver/messages.npk", "if (!behind && d.file.i != 0i64) { drop put(o, raw name_text(s, d.file)); drop put(o, \": \"); }", ""),
    ("cases", "read/archive.npk", "if (over || c < 48i64 || c >= 48i64 + base) { pass NO_NUMBER; }", "if (c < 48i64 || c >= 48i64 + base) { pass NO_NUMBER; }"),
    ("cases", "read/archive.npk", "if (!(raw has_text(b, h + END_AT, HEADER_END)))", "if (false)"),
    ("cases", "read/archive.npk", "if (len > size - contents) { pass raw refuse(s, ARC_CUT, at, \"\"); }", ""),
    ("cases", "read/archive.npk", "if (size - at < HEADER_LEN) { pass raw refuse(s, ARC_CUT, at, \"\"); }", "if (size - at < HEADER_LEN) { pass true; }"),
    ("cases", "read/archive.npk", "if (at < 0i64) { pass NO_NAME; }", ""),
    ("cases", "read/archive.npk", "if (rows.ptr[i] == 10u8 && i > at && rows.ptr[i - 1i64] == 47u8)", "if (rows.ptr[i] == 47u8)"),
    ("cases", "objects/elf.npk", "== STB_LOCAL) { continue; }", "== STB_LOCAL) { }"),
    ("cases", "objects/elf.npk", "if ((raw u16_at(b, at + 6i64, false)) == SHN_UNDEF) { continue; }", ""),
    ("cases", "objects/elf.npk", "if (i == count) { pass true; } // an object without symbols", "if (i == count) { pass false; }"),
    ("cases", "edit/add.npk", "if ((src.mode & TYPE_BITS) == TYPE_DIRECTORY)", "if (false)"),
    ("cases", "edit/add.npk", "name: raw last_part(s, path),", "name: path,"),
    ("cases", "edit/add.npk", "if (!(raw add_file(s, s.opts.words[i]))) { good = false; }", "discard(raw add_file(s, s.opts.words[i]));"),
    ("thin", "layout/places.npk", "y.table_len = y.table_len + len + 2i64;", "y.table_len = y.table_len + len + 1i64;"),
    ("thin", "layout/places.npk", "if (y.table_len > 0i64) { at = raw place_after(at, y.table_len); }", ""),
    ("cases", "layout/places.npk", "names_len = names_len + (raw name_len(s, s.symbols[e.first_symbol + k])) + 1i64;", "names_len = names_len + (raw name_len(s, s.symbols[e.first_symbol + k]));"),
    ("thin", "emit/writer.npk", "s.places[i].header", "s.places[i].contents"),
    ("cases", "emit/writer.npk", "if (len < y.index_len) { drop put_byte(o, 0u8); }", ""),
    ("cases", "emit/writer.npk", "if ((e.len % 2i64) != 0i64) { drop put_byte(o, 10u8); }", ""),
    ("cases", "emit/writer.npk", "if (len > y.table_len) { drop put_byte(o, 10u8); }", "if (len > y.table_len) { drop put_byte(o, 0u8); }"),
    ("cases", "emit/header.npk", "drop put_field(o, group, GROUP_WIDTH);\n    drop put_octal(o, mode);", "drop put_field(o, group, GROUP_WIDTH);\n    drop put_number(o, mode, 0i64);"),
    ("cases", "emit/commit.npk", "fixed int64:NEW_MODE = 438i64;", "fixed int64:NEW_MODE = 420i64;"),
    ("cases", "npkar.npk", "if (o.fault != 0i64 && o.fault != EPIPE)", "if (o.fault != 0i64)"),
    ("cases", "npkar.npk", "drop say(@s, FILE_WRITE, raw name_add(@s, \"standard output\"), raw error_words(o.fault));", ""),
]


def files():
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "src", "tests", "scripts"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [name for name in out.splitlines() if (ROOT / name).exists()]


def plant(number, names):
    """Nothing if the fault is found, or what went wrong."""
    gate, path, there, instead = FAULTS[number]
    with tempfile.TemporaryDirectory(prefix="npkar-planted-") as folder:
        copy = pathlib.Path(folder)
        for name in names:
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, copy / name)
        os.symlink(ROOT / ".nitpick", copy / ".nitpick")
        source = copy / "src" / path
        text = source.read_text()
        if text.count(there) != 1:
            return f"{path} has this {text.count(there)} times: {there!r}"
        source.write_text(text.replace(there, instead))
        r = subprocess.run(["scripts/build.sh", "-O0", "src/npkar.npk", "build/npkar-O0"], cwd=copy, capture_output=True, text=True)
        if r.returncode:
            return f"it can't be built: {(r.stdout + r.stderr)[:300]}"
        os.symlink("npkar-O0", copy / "build/npkar")
        r = subprocess.run(GATES[gate], cwd=copy, capture_output=True, text=True, env={**os.environ, "NPKAR": str(copy / "build/npkar-O0")})
        if r.returncode == 0:
            return f"`{gate}` doesn't find it"
        if r.returncode != 1 or "Traceback" in r.stderr:
            return f"`{gate}` ends with {r.returncode}: {r.stderr[-300:]}"
        return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--some", action="store_true")
    parser.add_argument("-j", type=int, default=max(2, (os.cpu_count() or 2) // 2))
    parser.add_argument("words", nargs="*")
    a = parser.parse_args()
    chosen = [i for i, fault in enumerate(FAULTS) if not a.words or str(i) in a.words or any(not w.isdecimal() and w in fault[1] for w in a.words)]
    if a.some:
        chosen = chosen[::max(1, len(chosen) // SOME)]
    if not chosen:
        parser.error("no fault is chosen by that")
    names, missed = files(), 0
    with concurrent.futures.ThreadPoolExecutor(a.j) as pool:
        for i, wrong in zip(chosen, pool.map(lambda i: plant(i, names), chosen)):
            if wrong:
                missed += 1
                print(f"{i}, {FAULTS[i][1]}, {FAULTS[i][2][:70]!r}: {wrong}")
    print(f"{len(chosen) - missed} of {len(chosen)} planted faults are found" + (f" ({len(FAULTS)} in all)" if len(chosen) < len(FAULTS) else ""))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
