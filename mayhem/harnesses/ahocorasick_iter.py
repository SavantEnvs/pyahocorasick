# Target: searching — Automaton.iter(string, start, end, ignore_white_space),
# iter_long, find_all and iterator .set() over an automaton built from the input
# (AutomatonSearchIter.c incl. the ignore_white_space loop, AutomatonSearchIterLong.c,
# Automaton.c add_word/make_automaton/find_all, trie.c, trienode.c, slist.c).
#
# Layout: nwords, words (len-prefixed), flags, start, end, then the haystack.


def fuzz(data):
    f = FDP(data)
    a = ahocorasick.Automaton()
    for i in range(f.byte() % 16):
        w = f.str()
        try:
            a.add_word(w, (i, w))
        except EXPECTED:
            pass
    flags = f.byte()
    start = f.int(2)
    end = f.int(2)
    hay2 = f.str()
    hay = f.rest().decode("utf-8", "replace")
    try:
        a.make_automaton()
    except EXPECTED:
        return
    ws = bool(flags & 1)
    try:
        if flags & 2:
            args = (hay, start, end) if flags & 4 else (hay, start)
        else:
            args = (hay,)
        list(a.iter(*args, ignore_white_space=ws))
    except EXPECTED:
        pass
    try:
        if flags & 8:
            list(a.iter_long(*args))
        else:
            list(a.iter_long(hay))
    except EXPECTED:
        pass
    try:
        out = []
        a.find_all(hay, lambda e, v: out.append((e, v)), *args[1:])
    except EXPECTED:
        pass
    try:
        it = a.iter(hay, ignore_white_space=ws)
        n = 0
        for _ in it:
            n += 1
            if n == (flags >> 4) + 1:
                it.set(hay2, bool(flags & 16))
            if n > 4096:
                break
    except EXPECTED:
        pass
