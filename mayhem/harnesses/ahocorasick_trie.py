# Target: the trie mutation/query API driven by an op sequence — add_word,
# remove_word, pop, exists, match, longest_prefix, get, keys/values/items with
# prefix/wildcard/how, clear, make_automaton + iteration interleaved with
# mutation, __reduce__/save+load round trip (Automaton.c, trie.c, trienode.c,
# AutomatonItemsIter.c, custompickle/save/*, utils.c), in every store mode and
# for both string and sequence (tuple of ints) keys.
import tempfile

_PATH = os.path.join(tempfile.gettempdir(), "ahocorasick_trie.%d.bin" % os.getpid())
_STORES = (ahocorasick.STORE_ANY, ahocorasick.STORE_INTS, ahocorasick.STORE_LENGTH)
_HOWS = (ahocorasick.MATCH_EXACT_LENGTH, ahocorasick.MATCH_AT_MOST_PREFIX,
         ahocorasick.MATCH_AT_LEAST_PREFIX)


def fuzz(data):
    f = FDP(data)
    mode = f.byte()
    store = _STORES[mode % 3]
    seq = bool(mode & 4)
    key_type = ahocorasick.KEY_SEQUENCE if seq else ahocorasick.KEY_STRING
    a = ahocorasick.Automaton(store, key_type)

    def key():
        r = f.raw()
        if seq:
            return tuple(r)
        return r.decode("utf-8", "replace")

    def value(i):
        if store == ahocorasick.STORE_ANY:
            return ("v", i)
        if store == ahocorasick.STORE_INTS:
            return i
        return None

    live = None
    ops = 0
    while f.remaining() and ops < 256:
        ops += 1
        op = f.byte() % 20
        try:
            if op <= 3:
                v = value(ops)
                if v is None:
                    a.add_word(key())
                else:
                    a.add_word(key(), v)
            elif op == 4:
                a.remove_word(key())
            elif op == 5:
                a.pop(key())
            elif op == 6:
                a.exists(key())
                a.match(key())
            elif op == 7:
                a.longest_prefix(key())
                a.get(key(), None)
            elif op == 8:
                k = key()
                w = f.byte()
                how = _HOWS[f.byte() % 3]
                if seq:
                    list(a.keys(k, w, how))
                    list(a.items(k, w, how))
                else:
                    list(a.keys(k, chr(w), how))
                    list(a.values(k, chr(w), how))
                    list(a.items(k, chr(w), how))
            elif op == 9:
                list(a.keys())
                list(a.items())
            elif op == 10:
                a.make_automaton()
            elif op == 11:
                live = a.keys() if f.byte() & 1 else a.iter(key() if not seq else key())
            elif op == 12:
                if live is not None:
                    next(live)
            elif op == 13:
                if not seq:
                    list(a.iter(key(), f.int(1), f.int(1), ignore_white_space=bool(f.byte() & 1)))
            elif op == 14:
                if not seq:
                    list(a.iter_long(key()))
            elif op == 15:
                a.clear()
            elif op == 16:
                b = ahocorasick.Automaton(*a.__reduce__()[1])
                list(b.items())
            elif op == 17:
                if store == ahocorasick.STORE_ANY:
                    a.save(_PATH, lambda v: repr(v).encode())
                    b = ahocorasick.load(_PATH, lambda s: s)
                else:
                    a.save(_PATH)
                    b = ahocorasick.load(_PATH, lambda s: s)
                list(b.items())
            elif op == 18:
                a.get_stats()
                a.dump()
                len(a)
                a.__sizeof__()
            else:
                ("x" if not seq else (1,)) in a
        except EXPECTED:
            pass
