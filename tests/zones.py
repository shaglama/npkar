#!/usr/bin/env python3
"""Gate `zones` (AT-13, plan doc 04 §7): `tv` shows the same dates as GNU ar, wherever the clocks are.

    zones.py [--zones N] [--seed N] [-j N]

For every time zone that this machine has a file for (or N of them), for as many random rules in $TZ, and for as
many made-up files: dates from 1900 to 2400, and the seconds around each change of the clocks. GNU ar asks
the C library, so that's what counts. Then 300 files of time zones are broken, and nothing may come of that but another
time.

The rules, the made-up files and the list of rules with mistakes are those of npkcee's tests/clock.py
(commit df6d073).
"""
import argparse
import concurrent.futures
import datetime
import os
import pathlib
import random
import struct
import subprocess
import sys
import tempfile
import zoneinfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests/cases"))
import harness  # noqa: E402
import model  # noqa: E402

FOLDER = pathlib.Path("/usr/share/zoneinfo")
EARLY, LATE = -2208988800, 13569465600  # 1900 and 2400
UTC = datetime.timezone.utc
MOST = 260  # dates for one zone

# Of a rule with a mistake in it, what's before that counts. The C library is of two minds about some of these.
BROKEN = ["EST5!", "EST5 ", "EST5x", "EST5,M3.2.0,M11.1.0", "EST5EDT!", "EST5EDT4EST", "EST5EDT,x,M11.1.0", "EST5EDT,M3.2.0,x",
          "EST5EDT,M3.2,M11.1", "EST5EDT,M13.2.0,M11.1.0", "EST5EDT,M3.6.0,M11.1.0", "EST5EDT,M3.2.7,M11.1.0", "EST5EDT,M3.2.0/x,M11.1.0",
          "EST5EDT,M3.2.0,M11.1.0x", "EST5EDT,J0,J5", "EST5EDT,J366,J5", "EST5EDT,366,5"]
# What's neither a file nor a rule is Greenwich's time, and so is nothing.
ODD_ZONES = ["", ":", "garbage", "No/Where", "/no/such/file", "XYZ", "AB3", "<+5", "EST5EDT4,M3.2.0,M11.1.0", "EST5EDT,M3.2.0",
             "zone.tab", "America", "/dev/zero", None]


def zones():
    """The names of all time zones that have a file."""
    found = []
    for path in sorted(FOLDER.rglob("*")):
        if path.is_file():
            with open(path, "rb") as f:
                if f.read(4) == b"TZif":
                    found.append(str(path.relative_to(FOLDER)))
    return found


def rule(dice):
    """A random rule, and the same with what the C library puts in for the days of the change if there are none."""
    def name():
        return dice.choice(["EST", "ABCDEF", "<+05>", "<-0330>", "<A1-b>", "xyz"])

    def hours(most):
        return (dice.choice(["", "", "+", "-"]) + str(dice.randint(0, most))
                + dice.choice(["", "", f":{dice.randint(0, 59)}", f":{dice.randint(0, 59):02}:{dice.randint(0, 59):02}"]))

    def change():
        day = dice.choice([f"M{dice.randint(1, 12)}.{dice.randint(1, 5)}.{dice.randint(0, 6)}", f"J{dice.randint(1, 365)}", str(dice.randint(0, 365))])
        return "," + day + dice.choice(["", f"/{dice.randint(0, 24)}", "/" + hours(167).lstrip("+")])

    whole = dice.choice(["", "", ":"]) + name() + hours(24)
    summer = dice.choice(["", name() + dice.choice(["", hours(24)])])
    days = dice.choice([change() + change(), change() + change(), ""]) if summer else ""
    return whole + summer + days, whole + summer + (days or ",M3.2.0,M11.1.0" if summer else "")


def made_up(dice, extra=0):
    """The file of a time zone with a few changes, and a rule for what comes after them (RFC 9636), and the
    seconds in it that were put in between two others. With `extra` it may name kinds of time that it doesn't have."""
    kinds = [struct.pack(">iBB", dice.choice([0, 3600, -18000, dice.randint(-86399, 86399)]), dice.randint(0, 1), 0) for _ in range(dice.randint(1, 4))]
    changes = sorted(dice.sample(range(-2 ** 31 + 1, 2 ** 32), dice.choice([0, 1, 1, 2, 3, 9])))
    odd = dice.choice([[], [], sorted(dice.sample(range(2 ** 31), dice.randint(1, 5)))])
    block = (b"".join(struct.pack(">q", t) for t in changes) + bytes(dice.randrange(len(kinds) + extra) for _ in changes) + b"".join(kinds) + b"ABC\0"
             + b"".join(struct.pack(">qi", t, i + 1) for i, t in enumerate(odd)))

    def sizes(*counts):
        return b"TZif2" + bytes(15) + struct.pack(">6i", *counts)

    data = (sizes(0, 0, 0, 0, 1, 4) + kinds[0] + b"ABC\0" + sizes(0, 0, len(odd), len(changes), len(kinds), 4) + block
            + b"\n" + rule(dice)[1].lstrip(":").encode() + b"\n")
    return data, changes, odd


def changes_in(data):
    """The changes in a time zone's file, and the seconds that were put in: from its second part, with 8 bytes for each time."""
    counts = struct.unpack(">6i", data[20:44])
    at = 44 + counts[3] * 5 + counts[4] * 6 + counts[5] + counts[2] * 8 + counts[1] + counts[0]
    counts = struct.unpack(">6i", data[at + 20:at + 44])
    changes = struct.unpack(f">{counts[3]}q", data[at + 44:at + 44 + 8 * counts[3]])
    odd = at + 44 + counts[3] * 9 + counts[4] * 6 + counts[5]
    return list(changes), [struct.unpack(">q", data[odd + 12 * i:odd + 12 * i + 8])[0] for i in range(counts[2])]


def changes_by_rule(name, years):
    """When the clocks of a zone change in years that only the rule at the end of its file tells of."""
    zone, found = zoneinfo.ZoneInfo(name), []

    def ahead(t):
        return datetime.datetime.fromtimestamp(t, UTC).astimezone(zone).utcoffset()

    for year in years:
        begin = int(datetime.datetime(year, 1, 1, tzinfo=UTC).timestamp())
        for a in range(begin, begin + 366 * 86400, 61 * 86400):
            b = a + 61 * 86400
            if ahead(a) != ahead(b):
                while a + 1 < b:
                    m = (a + b) // 2
                    a, b = (m, b) if ahead(m) == ahead(a) else (a, m)
                found.append(b)
    return found


def dates(dice, changes, odd=()):
    """Some that say nothing, and the seconds around each change and around those that were put in."""
    near = [t + by for t in dice.sample(changes, min(len(changes), MOST // 3)) + list(odd) for by in (-1, 0, 1)]
    return [t for t in near + [dice.randint(EARLY, LATE) for _ in range(40)] if EARLY <= t <= LATE]


def in_another_folder(folder):
    """Nothing if $TZDIR says where the files of time zones are."""
    (pathlib.Path(folder) / "ours").mkdir()
    (pathlib.Path(folder) / "ours/Place").write_bytes((FOLDER / "Asia/Kolkata").read_bytes())
    r = subprocess.run([*harness.tools("npkar")[0], "tv", pathlib.Path(folder) / "some.a"], capture_output=True, text=True,
                       env={"TZ": "Place", "TZDIR": f"{folder}/ours"}, timeout=60)
    return "" if " 05:30 1970 " in r.stdout else f"with TZDIR: {r.stdout[:60]}"


def same(folder, number, zone, for_gnu, times):
    """Nothing if npkar and GNU ar say the same, or what they say."""
    archive = pathlib.Path(folder) / f"{number}.a"
    archive.write_bytes(model.gnu([model.Member("m", date=t) for t in times]))
    out = []
    for tool, tz in ((harness.tools("npkar")[0], zone), (harness.tools("gnu")[0], for_gnu)):
        env = {k: v for k, v in os.environ.items() if k not in ("TZ", "TZDIR")}
        env.update({"LC_ALL": "C"}, **({} if tz is None else {"TZ": tz}))
        r = subprocess.run([*tool, "tv", archive], capture_output=True, text=True, env=env, timeout=60)
        if r.returncode or r.stderr:
            return f"TZ={tz}: exit {r.returncode}, {r.stderr[:300]}"
        out.append(r.stdout.splitlines())
    archive.unlink()
    wrong = [f"{t}: {a[24:]!r}, and GNU ar has {b[24:]!r}" for t, a, b in zip(times, *out) if a != b]
    if len(out[0]) != len(times):
        wrong.append(f"{len(out[0])} lines for {len(times)} members")
    return f"TZ={zone}: {len(wrong)} of {len(times)} wrong: {'; '.join(wrong[:3])}" if wrong else ""


def broken(folder, number, data):
    """Nothing if npkar survives a file that makes no sense."""
    path = pathlib.Path(folder) / f"broken{number}"
    path.write_bytes(data)
    r = subprocess.run([*harness.tools("npkar")[0], "tv", pathlib.Path(folder) / "some.a"], capture_output=True, env={"TZ": str(path)}, timeout=60)
    return "" if r.returncode == 0 and r.stdout.count(b"\n") == 9 else f"a broken file, {data[:60].hex()}...: exit {r.returncode}, {r.stderr[:200]}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zones", type=int, metavar="N", help="only N of the zones")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("-j", type=int, default=max(2, min(8, os.cpu_count() or 2)))
    a = parser.parse_args()
    dice = random.Random(a.seed)
    names = zones()
    if len(names) < 100:
        sys.exit(f"only {len(names)} time zones in {FOLDER}: is tzdata there?")
    if a.zones:
        names = dice.sample(names, min(a.zones, len(names)))
    with tempfile.TemporaryDirectory(prefix="npkar-zones-") as folder:
        jobs = []
        for name in names:
            changes, odd = changes_in((FOLDER / name).read_bytes())
            jobs.append((name, name, dates(dice, changes + changes_by_rule(name, (2038, 2100, 2399)), odd)))
        for name in names[::20]:
            jobs += [(way, way, dates(dice, [])) for way in (":" + name, str(FOLDER / name))]
        for i in range(len(names)):
            mine, whole = rule(dice)
            jobs.append((mine, whole, [dice.randint(EARLY, LATE) for _ in range(120)]))
            data, changes, odd = made_up(dice, extra=1 if i % 10 == 0 else 0)
            path = pathlib.Path(folder) / f"zone{i}"
            path.write_bytes(data)
            jobs.append((str(path), str(path), dates(dice, changes, odd)))
        jobs += [(zone, "EST5", dates(dice, [])) for zone in BROKEN] + [(zone, zone, dates(dice, [])) for zone in ODD_ZONES]
        (pathlib.Path(folder) / "some.a").write_bytes(model.gnu([model.Member("m", date=10 ** i) for i in range(9)]))
        damaged = []
        for _ in range(300):
            data = bytearray((FOLDER / dice.choice(names)).read_bytes() if dice.random() < 0.5 else made_up(dice)[0])
            for _ in range(dice.randint(1, 6)):
                data[dice.randrange(min(len(data), dice.choice([60, 300, 5000])))] = dice.choice([0, 1, 127, 128, 255, dice.randrange(256)])
            damaged.append(bytes(data[:dice.choice([len(data), len(data), dice.randrange(len(data))])]))
        with concurrent.futures.ThreadPoolExecutor(a.j) as pool:
            found = list(pool.map(lambda job: same(folder, job[0], *job[1]), enumerate(jobs)))
            found += list(pool.map(lambda job: broken(folder, *job), enumerate(damaged)))
        found.append(in_another_folder(folder))
    wrong = [line for line in found if line]
    print("\n".join(wrong[:20]))
    print(f"{len(names)} time zones, {len(jobs) - len(names)} rules and other files, {sum(len(job[2]) for job in jobs)} dates: {len(wrong)} differ from GNU ar's")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
