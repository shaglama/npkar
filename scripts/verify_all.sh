#!/usr/bin/env bash
# Builds npkar at -O0 and at -O2 and runs the gates of the plan (doc 05 §4), several at a time.
#
#   scripts/verify_all.sh [--quick] [--skip GATE]... [GATE...]
#
#   --quick      leave out what takes long; before a push this is enough
#   --skip GATE  leave this one out
#   --list       name the gates
#   GATE...      run only these
#
# What a gate prints goes to build/verify/GATE.log. JOBS says how many run at a time, by default one for
# each processor. LLVM_BIN and NIKOS_BIN say where these tools are (docs/TESTING.md). A gate that isn't
# run hasn't passed: the last line names it.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

export LLVM_BIN=${LLVM_BIN:-/usr/lib/llvm-20/bin}
export NIKOS_BIN=${NIKOS_BIN:-$HOME/.local/nikos/bin}
JOBS=${JOBS:-$(nproc)}
LOGS=build/verify

# Name, command, and what it stands for. The slowest come first, so that none is waited for at the end.
gates=(
    "proofs|python3 tests/proofs/run.py|AT-08: what the arithmetic promises holds for every number"
    "planted|python3 tests/planted.py --some|AT-09: the gates find mistakes in npkar, some of the list"
    "diff|python3 tests/diff_ar.py|AT-16: random jobs come out the same as with GNU ar"
    "self-test|python3 tests/cases/self_test.py|AT-03: the cases find a wrong archiver"
    "cases-gnu|python3 tests/cases/run.py --tool gnu|AT-03: what the cases say of GNU ar is so"
    "cases-llvm|python3 tests/cases/run.py --tool llvm|AT-03: what they say of llvm-ar is so"
    "cases-O0|env NPKAR=build/npkar-O0 python3 tests/cases/run.py|AT-10: the same with npkar built at -O0"
    "cases|python3 tests/cases/run.py|AT-10: npkar does what the cases say"
    "symbols|python3 tests/symbols.py|AT-14: npkar finds in objects what GNU ar and llvm-ar have in their indexes"
    "malformed|python3 tests/malformed.py|AT-12: damaged input does no harm"
    "stopping|python3 tests/stopping.py|AT-15: whatever stops npkar, the archive is the old one or the new one"
    "real|python3 tests/real.py|AT-21: the libraries of this machine come out the same as with GNU ar"
    "links|python3 tests/links.py|AT-18: linkers find what they need in the archives, and the programs run"
    "rung2|python3 tests/trophies/rung2_libraries.py|AT-22: real C libraries are those of GNU ar, and pass their own tests"
    "rung3|python3 tests/trophies/rung3_system.py|AT-22: all libraries for C, C++ and LLVM come out the same as with GNU ar"
    "rung4|python3 tests/trophies/rung4_kernel.py|AT-23: the Linux kernel is the same as with GNU ar, and starts"
    "rung6|python3 tests/trophies/rung6_suite.py|AT-23: the five tools of the family build a program, and nobody else helps"
    "zones|python3 tests/zones.py|AT-13: tv shows the dates that GNU ar shows, in every time zone"
    "thin|python3 tests/thin/run.py|AT-07: the shortest way through, up to a program that runs"
    "rung1|python3 tests/trophies/rung1_itself.py|AT-22: npkar is linked from its own archives, and is the same program"
    "rung5|python3 tests/trophies/rung5_other_systems.py|AT-23: zlib for Windows and macOS is archived as by llvm-ar, and linked"
    "contracts|python3 tests/contracts/check.py --self-test|AT-05: the constants and messages are those of the plan"
    "units|python3 tests/units/run.py --self-test|AT-06: the parts that can be called alone"
    "repeat|python3 tests/repeat.py|AT-17: the same command makes the same archive, wherever it runs"
    "reports|python3 tests/reports.py|AT-19: the list as JSON and --check say what somebody else finds in an archive"
    "audit|python3 tests/ar_audit.py --self-test|AT-11: a reader that shares nothing with npkar knows right archives from wrong ones"
    "seed|tests/at01_seed.sh|AT-01: the compiler makes a program that works"
    "nikos|python3 tests/at02_nikos.py --self-test|AT-02: no number stops the arithmetic of the formats"
    "plan|python3 tests/check_plan.py --self-test|AT-04: plan, cases, scripts and documents agree"
    "docs|python3 tests/check_docs.py --self-test|AT-04: the examples and tables of the documents say what npkar does"
    "speed|python3 tests/speed.py|AT-20: 10,000 members take npkar no longer than it may, and no more memory"
)
long=(proofs planted diff self-test malformed real links rung2 rung3 rung4 rung6 speed)
alone=(speed) # once all others are done, since they'd disturb it

list=0 only=() skip=()
while [ $# -gt 0 ]; do
    case $1 in
        --quick) skip+=("${long[@]}") ;;
        --list) list=1 ;;
        --skip) [ $# -gt 1 ] || { echo "--skip needs the name of a gate" >&2; exit 2; }; shift; skip+=("$1") ;;
        -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;;
        -*) echo "$0: unknown option $1" >&2; exit 2 ;;
        *) only+=("$1") ;;
    esac
    shift
done

has() { # has WORD LIST...
    local word=$1 other
    shift
    for other in "$@"; do [ "$word" = "$other" ] && return 0; done
    return 1
}

names=()
for gate in "${gates[@]}"; do names+=("${gate%%|*}"); done
if [ "$list" = 1 ]; then
    for gate in "${gates[@]}"; do printf '%-14s %s\n' "${gate%%|*}" "${gate##*|}"; done
    exit 0
fi
for name in ${only[@]+"${only[@]}"} ${skip[@]+"${skip[@]}"}; do
    has "$name" "${names[@]}" || { echo "$0: there's no gate $name; --list names them" >&2; exit 2; }
done

# Two at once would build into the same files, and each would call the other's work a fault.
mkdir -p build
exec 9>build/verify.lock
flock -n 9 || { echo "$0: it's running here already. Name several gates in one call, or use another worktree" >&2; exit 2; }
rm -rf "$LOGS"
mkdir -p "$LOGS"
# The compiler first, once: several gates want it, and they'd all build it.
scripts/toolchain.sh >"$LOGS/toolchain.log" 2>&1 || { tail -n 5 "$LOGS/toolchain.log"; echo "there's no compiler" >&2; exit 1; }

echo "building npkar at -O0 and -O2"
scripts/build.sh -O0 src/npkar.npk build/npkar-O0 >"$LOGS/build-O0.log" 2>&1 & o0=$!
scripts/build.sh -O2 src/npkar.npk build/npkar >"$LOGS/build-O2.log" 2>&1 & o2=$!
wait $o0 || { cut -c1-300 "$LOGS/build-O0.log"; echo "npkar can't be built at -O0" >&2; exit 1; }
wait $o2 || { cut -c1-300 "$LOGS/build-O2.log"; echo "npkar can't be built at -O2" >&2; exit 1; }

run_gate() { # run_gate NAME COMMAND...
    local name=$1 began=$EPOCHREALTIME status
    shift
    "$@" >"$LOGS/$name.log" 2>&1
    status=$?
    awk -v s="$status" -v a="$began" -v b="$EPOCHREALTIME" 'BEGIN { printf "%d %.1f\n", s, b - a }' >"$LOGS/$name.rc"
}

running=0 left_out=()
for gate in "${gates[@]}"; do
    IFS='|' read -r name command about <<<"$gate"
    if has "$name" ${skip[@]+"${skip[@]}"} || { [ ${#only[@]} -gt 0 ] && ! has "$name" "${only[@]}"; }; then
        left_out+=("$name")
        continue
    fi
    if has "$name" "${alone[@]}"; then
        wait
        running=0
    fi
    if [ "$running" -ge "$JOBS" ]; then
        wait -n
        running=$((running - 1))
    fi
    # shellcheck disable=SC2086 # the command is a list of words
    run_gate "$name" $command &
    running=$((running + 1))
done
wait

passed=0 failed=()
for gate in "${gates[@]}"; do
    IFS='|' read -r name command about <<<"$gate"
    [ -f "$LOGS/$name.rc" ] || continue
    read -r status seconds <"$LOGS/$name.rc"
    if [ "$status" = 0 ]; then
        passed=$((passed + 1))
        verdict=PASS
    else
        failed+=("$name")
        verdict=FAIL
    fi
    printf '[%s] %-14s %6ss  %s\n' "$verdict" "$name" "$seconds" "$about"
done
for name in ${failed[@]+"${failed[@]}"}; do
    if [ "$(wc -l <"$LOGS/$name.log")" -gt 60 ]; then # what's wrong stands first, and the count last
        printf '\n=== the beginning of %s ===\n' "$LOGS/$name.log"
        head -n 20 "$LOGS/$name.log" | cut -c1-600
    fi
    printf '\n=== the end of %s ===\n' "$LOGS/$name.log"
    tail -n 40 "$LOGS/$name.log" | cut -c1-600
done

echo
echo "$passed passed, ${#failed[@]} failed, ${#left_out[@]} not run${left_out[*]:+ (${left_out[*]})}"
[ ${#failed[@]} -eq 0 ] && [ "$passed" -gt 0 ]
