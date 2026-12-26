"""Check one complete title including raw-to-output identity of an untrimmed test render."""

import io
import json

import numpy as np
import soundfile as sf

import catalog  # noqa: F401  # isort: skip
from repair_first import require

from migration_media import OUT, db
from selection_store import query

book = "alice-in-wonderland"
m = json.loads((OUT / (book + ".manifest.json")).read_text())


def check():
    (n,) = query(f"select count(*) from audio_reader_unit where book='{book}'")
    require(n == m["counts"]["units"], "unit inventory")
    verified = list(
        query(
            f"""select json_build_array(u.lang,u.page,u.par,u.sentence_id,u.lo,u.hi,p.voice,x.campaign,encode(x.master_sha,'hex'),x.start_sample,x.end_sample,x.word_lo,x.word_hi,x.token_map) from audio_playback_plan p join audio_reader_unit u using(unit_sha) join audio_playback_part x using(plan_id) where p.mode='extract' and x.extraction='verified' and u.book='alice-in-wonderland' and p.batch_sha=decode('{m["batch"]}','hex') order by u.lang,u.page,u.par,p.voice,u.lo"""
        )
    )
    require(len(verified) == m["counts"]["sentence.extract.ok"], "cut inventory")
    bymaster = {}
    checked = set()
    for l, page, par, sid, lo, hi, v, c, h, a, b, i, j, tm in verified:
        require(
            lo <= tm[0][0] and tm[-1][1] <= hi and tm[0][2] == i and tm[-1][3] == j,
            "ownership",
        )
        key = l, page, par, v, h
        if key in bymaster:
            prev, end = bymaster[key]
            require(end <= a and (prev != lo or end == a), "join")
        bymaster[key] = hi, b
        if v in checked:
            continue
        checked.add(v)
        path = (
            db(c + ".db")
            .execute("select value from meta where key='store'")
            .fetchone()[0]
        )
        with sf.SoundFile(f"{path}/{h[:2]}/{h[2:4]}/{h}.flac") as f:
            f.seek(a)
            x = f.read(b - a, dtype="int16")
        data = io.BytesIO()
        sf.write(data, x, 24000, format="WAV", subtype="PCM_16")
        data.seek(0)
        require(
            len(x) == b - a and np.array_equal(x, sf.read(data, dtype="int16")[0]),
            "raw timeline",
        )
    print("pilot", n, len(verified), sorted(checked))


if __name__ == "__main__":
    check()
