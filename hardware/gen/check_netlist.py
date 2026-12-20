import sys
sys.path.insert(0, __file__.rsplit("\\",1)[0].rsplit("/",1)[0])
from sexpr import parse, find, find1
from design import nets
root = parse(open(sys.argv[1], encoding="utf8").read())
got = {}
for n in find(find1(root, "nets"), "net"):
    name = find1(n, "name")[1].lstrip("/")
    pins = {(find1(x, "ref")[1], find1(x, "pin")[1]) for x in find(n, "node")}
    got[name] = pins
want = {k: set(v) for k, v in nets().items()}
bad = 0
want = {k: {p for p in v if not p[0].startswith("#")} for k, v in want.items()}
for k in sorted(set(want) | set(got)):
    if k.startswith("unconnected") or k.startswith("Net-("):
        continue
    w, g = want.get(k, set()), got.get(k, set())
    if w != g:
        bad += 1
        print("MISMATCH", k, "missing", sorted(w - g), "extra", sorted(g - w))
print("nets checked:", len(want), "mismatches:", bad)
