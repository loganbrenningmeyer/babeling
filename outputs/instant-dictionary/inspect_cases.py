import json, sys
from sample import work

a = json.loads((work / "audit.json").read_text())
for group in sys.argv[2:]:
    print(group)
    for i, r in enumerate(a[group][: int(sys.argv[1])]):
        print(
            i,
            r["direction"],
            r["source"],
            "|",
            r["translation"],
            "→",
            (r["choice"] or ["–"])[-1][:120],
        )
