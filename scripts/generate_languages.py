"""Render checked-in modules so each build only needs its own source tree."""

import argparse
import json
import re
from pathlib import Path
from pprint import pformat

ROOT = Path(__file__).resolve().parents[1]
HEADER = "Generated from config/languages.json by scripts/generate_languages.py. Do not edit."
CAPABILITIES = {
    "txt",
    "epub",
    "pdf",
    "catalog",
    "catalogBuild",
    "interface",
    "eld",
    "dictionaryExplorer",
    "morphology",
    "betaWorker",
    "keyboardStudy",
    "listeningRecall",
    "inlineWords",
}


def validate(rows):
    seen = set()
    for row in rows:
        code = row["code"]
        if not re.fullmatch("[a-z]{2}", code) or code in seen:
            raise ValueError(f"Invalid or duplicate language {code}")
        seen.add(code)
        if row["direction"] not in ("ltr", "rtl") or not all(
            row[k] for k in ("name", "native", "palette")
        ):
            raise ValueError(f"Invalid metadata for {code}")
        if "beta" in row and not re.fullmatch("[A-Z_]+", row["beta"]):
            raise ValueError(f"Invalid beta flag for {code}")
        caps = set(row["capabilities"])
        if caps - CAPABILITIES or not {"txt", "epub"} <= caps:
            raise ValueError(f"Invalid capabilities for {code}")
        engine = row["segmenter"]
        if engine["engine"] == "spacy":
            if not all(engine[k] for k in ("model", "opening", "closing")):
                raise ValueError(f"Incomplete spaCy configuration for {code}")
        elif engine["engine"] not in {"arabic", "korean", "japanese"}:
            raise ValueError(f"Unknown segmenter for {code}")
        if not all(row["speech"][k] for k in ("locale", "voice", "model")):
            raise ValueError(f"Incomplete speech configuration for {code}")


def render(rows):
    validate(rows)

    def codes(cap):
        return [r["code"] for r in rows if cap in r["capabilities"]]

    def mapping(key):
        return {r["code"]: r[key] for r in rows if key in r}

    def ts(value):
        return json.dumps(value, ensure_ascii=False)

    # Next only inlines public environment variables accessed by literal name.
    web = [
        f"// {HEADER}",
        f"export const LANGUAGE_ORDER = {ts(list(mapping('name')))} as const;",
        "export type TextLang = (typeof LANGUAGE_ORDER)[number];",
    ]
    for flag in dict.fromkeys(mapping("beta").values()):
        web.append(
            f'export const {flag}_BETA = process.env.NEXT_PUBLIC_{flag}_BETA === "1";'
        )
    web.append("export const LANGUAGES = {")
    for row in rows:
        data = {k: row[k] for k in ("native", "direction", "palette")}
        enabled = row["beta"] + "_BETA" if "beta" in row else "true"
        web.append(f'  {row["code"]}: {ts(data)[:-1]}, "enabled": {enabled}}},')
    web.extend(["} as const;", "export const CAPABILITIES = {"])
    for cap in sorted(CAPABILITIES - {"betaWorker", "catalogBuild"}):
        web.append(f"  {cap}: {ts(codes(cap))},")
    web.extend(
        [
            "} as const;",
            "export const IMPORT_ALIASES = new Map<string, TextLang>("
            + ts([[v, k] for k, v in mapping("alias").items()])
            + ");",
        ]
    )
    yield "apps/web/types/languages.generated.ts", "\n".join(web) + "\n"

    def python_module(**constants):
        return (
            f"# {HEADER}\n"
            + "\n".join(
                f"{name} = {pformat(value, sort_dicts=False)}"
                for name, value in constants.items()
            )
            + "\n"
        )

    names = mapping("name")
    speech = mapping("speech")
    engines = mapping("segmenter")
    yield "services/api/src/api/languages_generated.py", python_module(
        LANGS=names,
        BETA_FLAGS=mapping("beta"),
        IMPORT_KINDS={
            r["code"]: tuple(
                k for k in r["capabilities"] if k in ("txt", "epub", "pdf")
            )
            for r in rows
        },
        CATALOG_BUILD_LANGS={c: names[c] for c in codes("catalogBuild")},
        CATALOG_LANGS=tuple(codes("catalog")),
        BETA_WORKER_LANGS=tuple(codes("betaWorker")),
        MORPHOLOGY_LANGS=tuple(codes("morphology")),
        SPEECHIFY_VOICES={c: (s["locale"], s["voice"]) for c, s in speech.items()},
        SPEECH_MODELS={c: s["model"] for c, s in speech.items()},
        WORD_PREFIXES={
            c: s["wordPrefix"] for c, s in speech.items() if "wordPrefix" in s
        },
        SPACY_MODELS=tuple(
            s["model"] for s in engines.values() if s["engine"] == "spacy"
        ),
        SEGMENTERS={c: s["engine"] for c, s in engines.items()},
    )

    def spacy(key):
        return {c: s[key] for c, s in engines.items() if s["engine"] == "spacy"}

    yield "packages/binaryalign/src/binaryalign/languages_generated.py", python_module(
        NLP_LANGS=spacy("model"),
        OPENING_MARKS=spacy("opening"),
        CLOSING_QUOTES=spacy("closing"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for filename, content in render(
        json.loads((ROOT / "config/languages.json").read_text())
    ):
        path = ROOT / filename
        if args.check:
            if not path.exists() or path.read_text() != content:
                raise SystemExit(
                    f"Stale {filename}. Run python scripts/generate_languages.py"
                )
        else:
            path.write_text(content)
