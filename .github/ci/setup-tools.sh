#!/usr/bin/env bash
# Gets what scripts/verify_all.sh needs onto a GitHub-hosted Ubuntu 26.04 runner.
#
#   .github/ci/setup-tools.sh
#
# LLVM and a few other packages come from Ubuntu's archive. The Nitpick compiler is built from source in
# .nitpick/ unless the cache had it. Packages, programs, the compiler's code and the compiler itself have to
# have the checksums of pins.env and tests/tools.toml, wherever they came from. binutils and GCC are the
# runner image's own and get its updates, so they're held to their versions only.
#
# With NPKAR_CI_SKIP_APT=1 the packages are fetched and checked but not installed, for a trial without root.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
. scripts/pins.sh # pin, die, sha256_of
. .github/ci/pins.env

export LLVM_BIN=/usr/lib/llvm-20/bin

# 1. The packages
folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
names=() files=()
fetch() { # fetch NAME VERSION FOLDER SHA256
    local file=$folder/$1_$2_amd64.deb least from got
    for least in 1000000 20000; do # bytes a second: a mirror that trickles is as bad as one that isn't there, as long as there's another
        for from in $UBUNTU_MIRRORS; do
            if curl -fsSL --retry 1 --connect-timeout 15 --speed-limit $least --speed-time 15 -o "$file" "$from/$3/${file##*/}"; then break 2; fi
            rm -f "$file"
        done
    done
    [ -f "$file" ] || die "no mirror has ${file##*/}"
    got=$(sha256_of "$file")
    [ "$got" = "$4" ] || die "${file##*/} has digest $got, and $4 is pinned"
    files+=("$file")
}
while IFS=: read -r name want; do
    fetch "$name" "$LLVM_PACKAGE_VERSION" "$LLVM_FOLDER" "$want"
    names+=("$name=1:$LLVM_PACKAGE_VERSION")
done <<<"$LLVM_PACKAGES"
fetch nasm "$NASM_PACKAGE_VERSION" "$NASM_FOLDER" "$NASM_SHA256"
names+=("nasm=$NASM_PACKAGE_VERSION")
echo "${#files[@]} packages fetched, and they're the pinned ones"
if [ "${NPKAR_CI_SKIP_APT:-0}" != 1 ]; then
    apt() { # apt WORDS...: with an end to a mirror that stalls
        local try
        for try in 1 2 3; do
            if sudo timeout -k 10 180 env DEBIAN_FRONTEND=noninteractive \
                apt-get -y -qq -o Acquire::Retries=2 -o Acquire::http::Timeout=20 "$@" >/dev/null; then return; fi
            echo "apt-get $1 failed or stalled ($try)" >&2
            sudo dpkg --configure -a
        done
        die "apt-get $1 doesn't get to its end"
    }
    apt update
    # shellcheck disable=SC2086 # a list of words
    apt install --no-install-recommends --allow-downgrades "${names[@]}" $OTHER_PACKAGES
    # What these depend on is there now. The files themselves replace what the runner prefers.
    sudo dpkg --install "${files[@]}" >/dev/null
fi

# 2. The programs
for name in llc opt ld.lld llvm-as llvm-ar llvm-nm clang; do
    want=$(pin llvm "$(tr .- __ <<<"$name")_sha256")
    got=$(sha256_of "$LLVM_BIN/$name")
    [ -n "$want" ] && [ "$got" = "$want" ] || die "$LLVM_BIN/$name has digest $got, and $want is pinned"
done
echo "LLVM $(pin llvm version) is as pinned"
is_version() { # is_version SECTION COMMAND...
    local want got
    want=$(pin "$1" version)
    got=$("${@:2}" 2>/dev/null | sed -n 1p) || true
    case " $got " in *[\ -]"$want"[\ .-]*) echo "$got" ;; *) die "$2 says \"$got\", and $want is pinned" ;; esac
}
is_version gnu_ar ar --version
is_version gnu_ar ranlib --version
is_version gcc gcc --version
is_version nasm nasm -v
for name in ar ranlib; do
    [ "$(sha256_of "$(readlink -f "$(command -v $name)")")" = "$(pin gnu_ar ${name}_sha256)" ] ||
        echo "$name is of the pinned version, but another build than the one in tests/tools.toml"
done
# Without these two, GNU ar leaves the symbols of GCC's and LLVM's own code out, without a word.
for plugin in liblto_plugin.so LLVMgold-20.so; do
    [ -e "/usr/lib/bfd-plugins/$plugin" ] || die "GNU ar has no plugin /usr/lib/bfd-plugins/$plugin"
done

# There may be more of them, and those of other versions of LLVM don't agree with this one in everything
echo "GNU ar's plugins: $(cd /usr/lib/bfd-plugins && echo *)"

# Ubuntu lets no program make a namespace of its own any more, unless it's told to. The units mount a file in one. From npkcee's
# setup-tools.sh (commit 9bf6199).
if ! unshare -Urm mount -t tmpfs none /mnt 2>/dev/null && [ "${NPKAR_CI_SKIP_APT:-0}" != 1 ]; then
    sudo sysctl -q -w kernel.apparmor_restrict_unprivileged_userns=0
fi
unshare -Urm mount -t tmpfs none /mnt || die "there's no mounting in a user's namespace"

# 3. The Nitpick compiler
commit=$(pin nitpick commit)
if [ ! -d .nitpick/.git ]; then
    git init -q .nitpick
    git -C .nitpick fetch -q --depth 1 "$(pin nitpick repo)" "$commit"
    git -C .nitpick checkout -q --detach FETCH_HEAD
fi
scripts/toolchain.sh # which checks the commit, the compiler's code and the runtime
got=$(sha256_of .nitpick/build/npkc)
[ "$got" = "$NPKC_SHA256" ] || die ".nitpick/build/npkc has digest $got, and $NPKC_SHA256 is pinned"
echo "the compiler is as pinned"

# 4. Z3
python3 -m venv build/venv
build/venv/bin/pip install -q --disable-pip-version-check --no-deps --only-binary=:all: --require-hashes -r .github/ci/requirements.txt
is_version z3 build/venv/bin/z3 --version
