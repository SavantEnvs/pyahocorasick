# Target: the unpickle constructor Automaton(bytes_list, kind, store, key_type,
# word_count, longest_word, values) — Automaton.c automaton_new, Automaton_pickle.c
# automaton_unpickle (raw node bytes, pointer fixup), src/pickle/pickle_data.c.
# This is exactly what pickle.loads() calls with the tuple from __reduce__; we feed
# the constructor directly instead of running CPython's pickle VM on the input.
#
# Layout: kind, store, key_type, nchunks, word_count(i32), longest_word(i32),
# nvalues, then nchunks x [len(u32) bytes], the rest is unused.


def fuzz(data):
    f = FDP(data)
    kind = f.byte()
    store = f.byte()
    key_type = f.byte()
    nchunks = f.byte() % 8
    word_count = f.int(4)
    longest = f.int(4)
    nvalues = f.byte()
    chunks = []
    for _ in range(nchunks):
        n = f.int(4, signed=False)
        chunks.append(f.take(n))
    values = list(range(nvalues)) if nvalues != 255 else None
    try:
        a = ahocorasick.Automaton(chunks, kind, store, key_type, word_count, longest, values)
    except EXPECTED:
        return
    try:
        len(a)
        a.get_stats()
        list(a.keys())
        list(a.values())
        a.dump()
        a.get("he", None)
        a.longest_prefix("hers")
        if a.kind == ahocorasick.AHOCORASICK:
            list(a.iter("ushers she hehe his hers"))
            list(a.iter_long("ushers she hehe his hers"))
        a.__reduce__()
        a.add_word("hers", 1)
        a.remove_word("he")
    except EXPECTED:
        pass
    del a
