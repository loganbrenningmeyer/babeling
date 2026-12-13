from pairs import pairs
from corpus import out, third
import collections, csv

issues = {
    46: "Truncated context before a name. Title or common noun is unclear.",
    61: "Losing one's head is an idiom.",
    74: "A question about the weather. The bare word is also the word for time.",
    129: "Weather, not elapsed time. The same ambiguity survives translation.",
    171: "Eagle stands for remarkable skill in a trade.",
    191: "The eagle metaphor needs context in this translation too.",
    195: "Taking the floor to speak. The isolated word misses this.",
    208: "The expression refers to everyone.",
    248: "Keeping a promise. Bare word leaves the sense unresolved.",
    274: "Tout le monde means everyone.",
    289: "A name follows in the original page. The local sentence context ended at the title.",
    374: "Figurative corruption, not a diagnosis.",
    401: "Tout le monde means everyone.",
    429: "This hôtel may be a private mansion rather than lodging.",
    444: "Fulfilling a promise.",
    585: "Men-at-arms is a unit.",
}
if third:
    issues = {
        3: "Libro mastro is a ledger. A bare book omits the accounting sense.",
        201: "Luna di miele and luna de miel both mean honeymoon. Moon is not the contextual meaning.",
        279: "A cloud of disappointment is figurative. The physical concept alone is insufficient.",
        379: "Closing the door on suspicion means ruling it out, not shutting a physical door.",
        410: "The wolves in the moral of this story represent human predators.",
        427: "The storm overtaking the ship appears to be a metaphor for a personal catastrophe. Context is insufficient.",
        544: "Crowded to the doors is an expression of fullness.",
        563: "Tomar el sol and prendere il sole refer to sunbathing.",
        585: "Father Macario is a religious title, not the family relationship selected by the concept list.",
        594: "A beehive opening is not clearly a physical door.",
    }


def save():
    sample = pairs[:600]
    print(
        len(pairs),
        len(sample),
        len(issues),
        len({a["book"] for a, b in sample}),
        len({(r["pair"][:2], r["lemma"]) for p in sample for r in p}),
        len({r["pair"] for p in sample for r in p}),
    )
    with (out / "review.csv").open("w") as f:
        w = csv.DictWriter(
            f, fieldnames=["cluster", "decision", "reason", *sample[0][0]]
        )
        w.writeheader()
        for i, p in enumerate(sample):
            for r in p:
                w.writerow(
                    dict(
                        cluster=i,
                        decision="defer" if i in issues else "accept",
                        reason=issues.get(i, ""),
                        **r,
                    )
                )


if __name__ == "__main__":
    save()
