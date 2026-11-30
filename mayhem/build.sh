#!/usr/bin/env bash
#
# mayhem/build.sh — build this repo's fuzz harness(es). EDIT per repo.
#
# Runs inside the commit image (mayhem/Dockerfile) as `mayhem` in /mayhem. The base image
# (ghcr.io/savantenvs/base) already exports the build contract — use these, don't redefine:
#   CC, CXX             stock clang / clang++
#   LIB_FUZZING_ENGINE  -fsanitize=fuzzer   (link into each harness that has a LLVMFuzzer entry)
#   SANITIZER_FLAGS     -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer
#                       (ASan + UBSan, both set to HALT — so Mayhem catches memory AND UB defects)
#   DEBUG_FLAGS         -g -gdwarf-3   (DWARF debug info — always on for fuzz/standalone builds,
#                       independent of the sanitizer off-switch; DWARF version must be < 4)
#   RUST_DEBUG_FLAGS    -C debuginfo=2 -C force-frame-pointers=yes -C llvm-args=-gdwarf-3
#                       (thread through RUSTFLAGS on every cargo-fuzz build)
#   GO_DEBUG_FLAGS      -gcflags=all=-N -l
#                       (thread through go build / go-fuzz-build so the linked ELF keeps symbols)
#   SRC                 /mayhem (the repo source)
#
# Contract: build EVERYTHING here — one runnable binary per fuzz harness, AND the project's test
# suite (so mayhem/test.sh only has to RUN it, never compile). Keep it ADDITIVE (build upstream as
# upstream documents; don't edit upstream files). IMPORTANT: build the PROJECT ITSELF with
# $SANITIZER_FLAGS and $DEBUG_FLAGS (not just the harness) so the fuzzed code is instrumented
# AND carries DWARF < 4 symbols — otherwise ASan/UBSan only see the harness, not the library
# you're trying to find bugs in, and backtraces won't resolve project source lines. Build the TEST
# suite with the project's NORMAL flags (a clean, independent build) so test.sh stays an honest
# functional oracle and won't false-fail on benign UB. Leave the test binary/runner where test.sh
# expects it.
set -euo pipefail

# clang rejects SOURCE_DATE_EPOCH='' (empty) — it must be unset or a valid integer.
[ -n "${SOURCE_DATE_EPOCH:-}" ] || unset SOURCE_DATE_EPOCH

# Build knobs come from the ENVIRONMENT (overridable), with sane defaults — no if-statements,
# just parameter-expansion fallbacks. Default sanitizers are the base's ASan+UBSan (halting); override
# per build via the Dockerfile's `--build-arg SANITIZER_FLAGS="..."`.
# NB: SANITIZER_FLAGS uses `=` (no colon) on purpose — `=` only fills when the var is UNSET, so an
# explicit EMPTY value (`--build-arg SANITIZER_FLAGS=`) is honored and builds with NO sanitizers
# (useful when you want the program's natural crash / full backtrace, not an ASan report). The other
# knobs use `:=` (default on empty too). MAYHEM_JOBS sets build parallelism (falls back to nproc).
: "${SANITIZER_FLAGS=-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer}"
# DEBUG_FLAGS carries DWARF debug info INDEPENDENTLY of the sanitizer off-switch (so an empty
# SANITIZER_FLAGS still yields DWARF symbols). DWARF MUST be < 4 (Mayhem triage can't read >=4); clang-19's
# plain `-g` emits DWARF-5, so `-gdwarf-3` is explicit. Apply $DEBUG_FLAGS to the fuzz/harness/standalone
# builds (NOT the test/oracle build). Rust/Go carry the same intent via their language flags below.
: "${DEBUG_FLAGS:=-g -gdwarf-3}"
: "${RUST_DEBUG_FLAGS:=-C debuginfo=2 -C force-frame-pointers=yes -C llvm-args=-gdwarf-3}"
: "${GO_DEBUG_FLAGS:=-gcflags=all=-N -l}"
: "${CC:=clang}" ; : "${CXX:=clang++}" ; : "${LIB_FUZZING_ENGINE:=-fsanitize=fuzzer}"
: "${MAYHEM_JOBS:=$(nproc)}"
# COVERAGE_FLAGS: empty by default → no effect on the normal oracle build. Set it via the Dockerfile's
# `--build-arg COVERAGE_FLAGS="-fprofile-instr-generate -fcoverage-mapping"` to instrument the TEST
# build for source-coverage measurement (how much of the project the test suite actually exercises —
# a quality signal for the oracle; complements the anti-reward-hack sabotage check). APPEND it to the
# test build's compile+link flags in step 3 (NOT the fuzz build); after `test.sh` runs, merge with
# `llvm-profdata` and report with `llvm-cov`. Empty value is honored (`=`, not `:=`).
: "${COVERAGE_FLAGS=}"
export SANITIZER_FLAGS DEBUG_FLAGS RUST_DEBUG_FLAGS GO_DEBUG_FLAGS CC CXX LIB_FUZZING_ENGINE MAYHEM_JOBS COVERAGE_FLAGS

cd "$SRC"

# pyahocorasick is a CPython extension built from ONE translation unit (src/pyahocorasick.c
# #includes every other src/*.c). We link that TU statically into small embedding programs
# (mayhem/harnesses/pyfuzz.c for the fuzzers, pyembed_main.c for the test interpreter), and
# register the module with PyImport_AppendInittab — so the extension itself carries the
# sanitizers + coverage, while CPython (apt libpython) stays uninstrumented.
OUT="$SRC/mayhem/build"            # gitignored by upstream's `build/` pattern
mkdir -p "$OUT"
PY_INC="$(python3-config --includes)"
PY_LIBS="$(python3-config --embed --ldflags)"
# Unicode build: upstream's default (setup.py defines AHOCORASICK_UNICODE unless AHOCORASICK_BYTES).
DEFS="-DAHOCORASICK_UNICODE"
TARGETS="ahocorasick_load ahocorasick_iter ahocorasick_unpickle ahocorasick_trie"

# 1) The extension, sanitized + coverage-instrumented, DWARF 3.
#    Two UBSan checks are relaxed for this TU only, because upstream trips them on EVERY valid
#    save/load/unpickle (so a halting check would stop each target on its seeds):
#      alignment   — the save/pickle code packs TrieNode structs and pointers at unaligned offsets
#                    of its byte buffers (src/custompickle/save/savebuffer.c:98,
#                    src/Automaton_pickle.c:382);
#      object-size — load's bsearch() key is a bare TrieNode* that addresspair_cmp reads through an
#                    AddressPair* (src/custompickle/load/module_automaton_load.c:193).
#    ASan and every other UBSan check stay on and halting.
#    (Only when sanitizers are on: the empty --build-arg SANITIZER_FLAGS= build passes no -f flags.)
NO_ALIGN=""
case "$SANITIZER_FLAGS" in *undefined*|*alignment*) NO_ALIGN="-fno-sanitize=alignment,object-size" ;; esac
$CC $SANITIZER_FLAGS $NO_ALIGN -fsanitize=fuzzer-no-link $DEBUG_FLAGS -O1 $DEFS $PY_INC \
    -c src/pyahocorasick.c -o "$OUT/pyahocorasick.fuzz.o"
$CXX $SANITIZER_FLAGS $DEBUG_FLAGS -c mayhem/lsan_off.cc -o "$OUT/lsan_off.o"
$CC $SANITIZER_FLAGS $DEBUG_FLAGS -c "$STANDALONE_FUZZ_MAIN" -o "$OUT/standalone_main.o"

# 2) One fuzzer + one standalone reproducer per Python driver. The driver source
#    (common.py + <target>.py) is compiled into the binary as DRIVER_SRC.
for t in $TARGETS; do
    gen="$OUT/gen-$t"
    mkdir -p "$gen"
    python3 -I - "$gen/driver_src.h" mayhem/harnesses/common.py "mayhem/harnesses/$t.py" <<'PY'
import sys
src = b"".join(open(p, "rb").read() + b"\n" for p in sys.argv[2:])
with open(sys.argv[1], "w") as f:
    f.write("static const unsigned char DRIVER_SRC[] = {")
    f.write(",".join(str(c) for c in src))
    f.write(",0};\n")
PY
    $CC $SANITIZER_FLAGS $DEBUG_FLAGS $PY_INC -I"$gen" -c mayhem/harnesses/pyfuzz.c -o "$gen/pyfuzz.o"
    $CXX $SANITIZER_FLAGS $DEBUG_FLAGS $LIB_FUZZING_ENGINE \
        "$gen/pyfuzz.o" "$OUT/pyahocorasick.fuzz.o" "$OUT/lsan_off.o" $PY_LIBS -o "$OUT/$t"
    $CXX $SANITIZER_FLAGS $DEBUG_FLAGS \
        "$OUT/standalone_main.o" "$gen/pyfuzz.o" "$OUT/pyahocorasick.fuzz.o" "$OUT/lsan_off.o" $PY_LIBS \
        -o "$OUT/$t-standalone"
done

# 3) Test oracle: the same TU with upstream's NORMAL flags (setup.py's -O2-ish, no sanitizers),
#    linked into a python3 interpreter that has the module built in. test.sh runs upstream's
#    pytest suite with it.
$CC -O2 $COVERAGE_FLAGS $DEFS $PY_INC -c src/pyahocorasick.c -o "$OUT/pyahocorasick.test.o"
$CC -O2 $COVERAGE_FLAGS $PY_INC -c mayhem/harnesses/pyembed_main.c -o "$OUT/pyembed_main.o"
$CC $COVERAGE_FLAGS "$OUT/pyembed_main.o" "$OUT/pyahocorasick.test.o" $PY_LIBS -o "$OUT/ahocorasick-python"

ls -l "$OUT"
