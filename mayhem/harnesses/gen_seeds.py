# Regenerates the committed seed corpora under mayhem/<target>/testsuite.
# Run with the project interpreter build.sh produces (from the repo root):
#   mayhem/build/ahocorasick-python mayhem/harnesses/gen_seeds.py
import os
import struct

import ahocorasick

ROOT = "mayhem"
WORDS = ["he", "she", "his", "hers", "ushers", "a", "ab", "abc", "żółw"]


def out(target, name, data):
    d = os.path.join(ROOT, target, "testsuite")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "wb") as f:
        f.write(data)


def automata():
    for store in (ahocorasick.STORE_ANY, ahocorasick.STORE_INTS, ahocorasick.STORE_LENGTH):
        for kind in ("empty", "trie", "aho"):
            a = ahocorasick.Automaton(store)
            if kind != "empty":
                for i, w in enumerate(WORDS):
                    if store == ahocorasick.STORE_ANY:
                        a.add_word(w, (i, w))
                    elif store == ahocorasick.STORE_INTS:
                        a.add_word(w, i)
                    else:
                        a.add_word(w)
            if kind == "aho":
                a.make_automaton()
            yield "s%d_%s" % (store, kind), a
    a = ahocorasick.Automaton(ahocorasick.STORE_INTS, ahocorasick.KEY_SEQUENCE)
    a.add_word((1, 2, 3), 7)
    a.add_word((1, 2), 8)
    a.make_automaton()
    yield "seq", a


tmp = "/tmp/gen_seeds.bin"
for name, a in automata():
    # ahocorasick_load: the save file itself
    if a.store == ahocorasick.STORE_ANY:
        a.save(tmp, lambda v: repr(v).encode())
    else:
        a.save(tmp)
    if a.kind != ahocorasick.EMPTY:  # an empty one trips a known exit (longest_prefix on a NULL root)
        out("ahocorasick_load", name, open(tmp, "rb").read())
    # ahocorasick_unpickle: the __reduce__ tuple in the driver's layout
    args = a.__reduce__()[1]
    if len(args) != 7:   # an EMPTY automaton reduces to Automaton()
        continue
    chunks, kind, store, key_type, count, longest, values = args
    nvalues = 255 if values is None else len(values)
    data = bytes([kind, store, key_type, len(chunks)]) + struct.pack("<ii", count, longest) + bytes([nvalues])
    for c in chunks:
        data += struct.pack("<I", len(c)) + c
    out("ahocorasick_unpickle", name, data)


def lp(s):
    b = s.encode() if isinstance(s, str) else bytes(s)
    return bytes([len(b)]) + b


# ahocorasick_iter: nwords, words, flags, start(i16), end(i16), hay2, haystack
for i, (flags, start, end, hay) in enumerate([
        (0, 0, 0, "ushers she hehe his hers"),
        (1, 0, 0, "ushers  he  "),
        (3, 2, 0, "u s h e r s   h e "),
        (7, 1, 9, "hers his she"),
        (8 | 2, 0, 5, "abcabc ab a"),
        (0x31, 0, 0, "she sells sea shells"),
]):
    data = bytes([len(WORDS)]) + b"".join(lp(w) for w in WORDS)
    data += bytes([flags]) + struct.pack("<hh", start, end) + lp("hehe hers") + hay.encode()
    out("ahocorasick_iter", "seed%d" % i, data)

# ahocorasick_trie: mode, then ops (see ahocorasick_trie.py)
ADD = b"\x00"
for mode in (0, 1, 2, 4, 5):
    ops = b""
    for w in WORDS[:6]:
        ops += ADD + lp(w)
    ops += b"\x06" + lp("he") + lp("hers")
    ops += b"\x07" + lp("hersx") + lp("she")
    ops += b"\x08" + lp("h") + b"?" + b"\x01"
    ops += b"\x09\x0a\x0b\x00\x0c\x0c"
    ops += b"\x0d" + lp("ushers he") + b"\x00\x7f\x01"
    ops += b"\x0e" + lp("ushers")
    ops += b"\x04" + lp("he") + b"\x05" + lp("his")
    ops += b"\x10\x11\x12\x13\x0f"
    out("ahocorasick_trie", "mode%d" % mode, bytes([mode]) + ops)
