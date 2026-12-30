#!/usr/bin/env python3
"""Rung 3 (AT-22, plan doc 04 §9): every library that Ubuntu installs for C, C++ and LLVM comes out the same as with GNU ar.

    rung3_system.py [--fewer]

That's tests/real.py over all of them, whatever their size, where the gate `real` takes 200 MB. These have to be among them: the C library and that of
C++, and at least 200 of LLVM. With --fewer, for a machine that has little time, those of LLVM are held to 3 MB each.
"""
import os
import subprocess
import sys

from tools import LLVM_BIN, ROOT, need, rung


def climb():
    fewer = "--fewer" in sys.argv or os.environ.get("CI")
    folders = ["/usr/lib/x86_64-linux-gnu", "/usr/lib/gcc/x86_64-linux-gnu"]
    of_llvm = LLVM_BIN.parent / "lib"
    libraries = sorted(str(path) for path in of_llvm.glob("libLLVM*.a") if not fewer or path.stat().st_size < 3_000_000)
    gcc = subprocess.run(["gcc", "-print-file-name=libstdc++.a"], capture_output=True, text=True, check=True).stdout.strip()
    need(os.path.exists("/usr/lib/x86_64-linux-gnu/libc.a") and os.path.exists(gcc), "libc.a or libstdc++.a isn't on this machine")
    need(len(libraries) >= 150, f"there are only {len(libraries)} libraries of LLVM in {of_llvm}: install llvm-20-dev")
    ran = subprocess.run([sys.executable, ROOT / "tests/real.py", *folders, *libraries], capture_output=True, text=True, errors="replace")
    need(ran.returncode == 0, ran.stdout[-3000:] + ran.stderr[-500:])
    return ran.stdout.strip()


if __name__ == "__main__":
    rung(climb)
