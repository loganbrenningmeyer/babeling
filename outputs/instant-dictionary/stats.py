import json, collections
from sample import work

data = json.load(open("counts.json"))


def total(s):
    return sum((collections.Counter(v) for v in s), collections.Counter())


t = total(data["stats"].values())
en = total(v for k, v in data["stats"].items() if k.endswith("-en"))
if __name__ == "__main__":
    print(t, en)
    for k, v in {"all": t, "*-en": en, **data["buckets"], **data["stats"]}.items():
        print(
            k,
            v["n"],
            *[
                round(100 * v[m] / v["n"], 2)
                for m in [
                    "current",
                    "retrieval",
                    "pos",
                    "lemma",
                    "align",
                    "strict",
                    "safe",
                    "lost",
                    "direct",
                ]
            ],
        )
