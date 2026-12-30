# shellcheck shell=sh disable=SC2034
# Sourced by the other scripts, from the repository's root. Reads tests/tools.toml, and takes LLVM
# from where LLVM_BIN says, or else from where Ubuntu puts it. No other place is searched.

pin() { # pin SECTION KEY
    awk -v s="[$1]" -v k="$2" '
        $0 == s { on = 1; next }
        /^\[/   { on = 0 }
        on && $1 == k { gsub(/"/, "", $3); print $3; exit }' tests/tools.toml
}

die() { echo "$0: $*" >&2; exit 1; }

LLVM_BIN=${LLVM_BIN:-/usr/lib/llvm-20/bin}

sha256_of() { sha256sum "$1" | cut -d ' ' -f 1; }

# Sets LLC, OPT, LLD and LLVM_AS to the programs in LLVM_BIN, each of the pinned version.
want_llvm() {
    want=$(pin llvm version)
    for t in llc opt ld.lld llvm-as; do
        [ -x "$LLVM_BIN/$t" ] || die "there's no $LLVM_BIN/$t: LLVM_BIN has to name the directory with LLVM $want"
        case $t in ld.lld) mark="LLD " ;; *) mark="LLVM version " ;; esac
        v=$("$LLVM_BIN/$t" --version 2>/dev/null | sed -n "s/.*$mark\\([0-9.]*\\).*/\\1/p" | head -n 1)
        [ "$v" = "$want" ] || die "$LLVM_BIN/$t is version '$v', and $want is pinned"
    done
    LLC=$LLVM_BIN/llc OPT=$LLVM_BIN/opt LLD=$LLVM_BIN/ld.lld LLVM_AS=$LLVM_BIN/llvm-as
}
