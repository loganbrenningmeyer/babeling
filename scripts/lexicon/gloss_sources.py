import json
import re
import sqlite3
import sys
from pathlib import Path

from .gloss_language import senses

rx = re.compile(
    r"\\[^\\]{1,90}\\|^Ähnliche Wörter|^Alle weiteren Informationen|\bWorttrennung\b|^Wikipedia-Artikel|^Audio\b|\b(?:Synonyme|Anagramme|Quellen|Referenzen|Synonyms|Antónimos|Sinónimos|Traductions|Étymologie|Hörbeispiele|Pronunciation|Usage notes|Esempi)\s*[:=]|(?:^|\s)→\s*\(|\s— \([^)]{4,}\d{4}|\[\d+\]$|\b(?:nominatif|accusatif|datif|génitif).*#|\S+\.(?:com|org|net|fr)/|\n[12]\d{3}\b|\b(?:ajouter|ajoutez|créer) (?:une |la |cette )?(?:définition|traduction)|^\S+\s*\(file\)|\b(?:masculin|féminin)(?:singulier|pluriel|invariable)|^(?:[^ ]+ ){0,2}[^ ]+\*\s*[A-ZÀ-Ü]"
)
rx2 = re.compile(
    r" — \(|\[Alt: Icône\]|page de discussion|cliqu(?:ez|ant) ici|définition (?:à|manquante)|definición imprecisa|^template:|:modèle:|^audio.*\(file\)|^(?:voir |see )?\[\[|^\S{0,40}\\[^\\]{1,70}\\|#[:*]|^[^ ]+\s*\* (?:[A-ZÀ-Ü])|^\(sans définition|^\[\d+\]$|\b(?:missing translation|please translate|translation needed)\b",
    re.I,
)

if __name__ == "__main__":
    db = sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + "?mode=ro", uri=True)
    with open(sys.argv[2], "w") as f:
        for a, w, p, e, u, o, g in senses(db):
            if rx.search(g) or rx2.search(g):
                print(
                    json.dumps([a, w, p, e, u, o, g, ["extra"]], ensure_ascii=False),
                    file=f,
                )
