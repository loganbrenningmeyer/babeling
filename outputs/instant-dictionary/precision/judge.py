import csv, json
from corpus import out

flags = {
    8: "Per niente al mondo is an emphatic expression, not a location.",
    45: "Echar mano a means reach for. The isolated body part misses the action.",
    106: "Cabeza refers to the mind here. The literal noun alone is insufficient.",
    141: "Fare carriera means to get ahead professionally.",
    235: "The nominal French passage is English boilerplate. An identical token is not reliable evidence of a French legal sense.",
    281: "Cantar victoria is to claim victory. Defer to the full expression.",
    356: "Avere fine is a construction meaning to come to an end.",
    460: "Avere ragione means to be right. A bare noun cannot explain the construction.",
    475: "Buen ojo refers to discernment. The parallel translation is also odd.",
    518: "Turn tail means to retreat. The aligned literal noun misses that.",
    536: "Bonne femme can refer to a woman without asserting her goodness.",
    634: "Im Gegenteil functions as on the contrary. Prefer the complete expression.",
    648: "Wonder may mean amazement rather than a marvel. Wunder alone is uncertain.",
    660: "Statut is not clearly natural for the state of compliance here.",
    702: "Mouton may lose the more specific ram sense.",
    745: "The expression means get out of one's mind. Head alone omits this.",
    814: "The reflexive construction means to be called.",
    830: "Nombre de guerra is an alias. The separate word war is misleading.",
    832: "Tener razón means to be right.",
    838: "Figurative spinning of seed capsules. Danser needs context.",
    860: "Waves overlapping. Literal combing is misleading.",
    870: "A cambio works together as in exchange.",
}


def mark():
    with (out / "draw.csv").open() as f:
        rows = list(csv.DictReader(f))
    for i, r in enumerate(rows):
        assert int(r["id"]) == i
        r["reason"] = flags.get(i, "")
        r["decision"] = "defer" if i in flags else "accept"
    with (out / "review.csv").open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for s in ["random", "breadth", "baseline"]:
        subset = [r for r in rows if r["group"] == s]
        print(
            s,
            len(subset),
            sum(r["decision"] == "defer" for r in subset),
            len(set((r["pair"][:2], r["lemma"]) for r in subset)),
            len(set(r["book"] for r in subset)),
            len(set(r["pair"] for r in subset)),
        )


if __name__ == "__main__":
    mark()
