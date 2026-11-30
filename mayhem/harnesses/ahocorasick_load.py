# Target: ahocorasick.load(path, deserializer) — the custom binary save-file
# loader (src/custompickle/load/*, custompickle.c header/footer checks, node
# loading + pointer fixup). The input IS the save file. A loaded automaton is
# then used (keys/values/iter/get_stats/dump) and destroyed.
import tempfile

_PATH = os.path.join(tempfile.gettempdir(), "ahocorasick_load.%d.bin" % os.getpid())


def fuzz(data):
    with open(_PATH, "wb") as f:
        f.write(data)
    try:
        a = ahocorasick.load(_PATH, lambda b: b)
    except EXPECTED:
        return
    try:
        len(a)
        a.get_stats()
        list(a.keys())
        list(a.values())
        list(a.items())
        a.dump()
        a.exists("he")
        a.match("he")
        a.longest_prefix("hers")
        if a.kind == ahocorasick.AHOCORASICK:
            list(a.iter("ushers she hehe his hers"))
            list(a.iter_long("ushers she hehe his hers"))
    except EXPECTED:
        pass
    del a
