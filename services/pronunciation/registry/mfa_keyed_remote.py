"""Run on Mac or inside PC WSL. Only transient files in a new private temporary directory."""

import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import closing
from pathlib import Path


def extract(db, items):
    """Join each interval to its own master. A missing tier never shifts another file."""
    data = {h: [] for h in items}
    seen = set()
    invalid = set()
    for h, voice, label in db.execute("""
        SELECT f.name,s.name,u.text FROM file f
        JOIN sound_file a ON a.file_id=f.id JOIN utterance u ON u.file_id=f.id
        JOIN speaker s ON s.id=u.speaker_id
    """):
        if h not in items:
            raise ValueError("Unexpected MFA file")
        if h in seen or items[h] != [voice, label]:
            invalid.add(h)
        seen.add(h)
    invalid.update(set(items) - seen)
    for h, start, end, word, duration in db.execute("""
        WITH speech AS (
            SELECT DISTINCT i.utterance_id FROM phone_interval i
            JOIN phone ph ON ph.id=i.phone_id
            WHERE ph.phone_type='non_silence' AND i.duration>0
        )
        SELECT f.name,i.begin,i.end,w.word,a.duration
        FROM word_interval i JOIN speech ON speech.utterance_id=i.utterance_id
        JOIN utterance u ON u.id=i.utterance_id JOIN file f ON f.id=u.file_id
        JOIN sound_file a ON a.file_id=f.id JOIN word w ON w.id=i.word_id
        WHERE i.duration>0 AND w.word_type!='silence'
        ORDER BY f.id,i.begin,i.id
    """):
        if word.strip():
            data[h].append([round(start, 3), round(end, 3), word])
        if end > duration + 0.05:
            invalid.add(h)
    for h in invalid:
        data[h] = []
    return data


def main():
    import soundfile as sf

    env = Path(sys.prefix)
    assert list((env / "conda-meta").glob("montreal-forced-aligner-3.4.5-*.json"))
    base = Path.home() / "Documents/MFA/pretrained_models"
    os.environ.update(
        PATH=str(env / "bin") + ":" + os.environ["PATH"],
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )
    with tempfile.TemporaryDirectory(
        prefix="babeling-mfa-", dir=Path.home() / "work"
    ) as name:
        os.chdir(name)
        with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as archive:
            for member in archive:
                if not member.isfile():
                    raise ValueError("Unexpected archive entry")
                archive.extract(member, filter="data")
        metadata = json.loads(Path("jobs.json").read_bytes())
        dictionary, model = metadata["models"]
        # Avoid libsoxr/OpenMP inside forked macOS feature workers.
        # Only resample temporary alignment inputs, never delivery audio.
        if sys.platform == "darwin":
            import zipfile

            import soxr

            with zipfile.ZipFile(base / "acoustic" / (model + ".zip")) as archive:
                meta = next(
                    n
                    for n in archive.namelist()
                    if Path(n).name in ("meta.json", "meta.yaml")
                )
                raw = archive.read(meta)
                if meta.endswith(".yaml"):
                    import yaml

                    settings = yaml.safe_load(raw)
                else:
                    settings = json.loads(raw)
                target = int(settings["features"]["sample_frequency"])
        for h, (voice, label) in metadata["items"].items():
            path = Path(h + ".flac")
            if hashlib.sha256(path.read_bytes()).hexdigest() != h:
                raise ValueError("Transfer drift")
            d = Path("corpus") / voice
            d.mkdir(parents=True, exist_ok=True)
            x, s = sf.read(path)
            if sys.platform == "darwin" and s != target:
                x, s = soxr.resample(x, s, target, quality="HQ"), target
            sf.write(d / (h + ".wav"), x, s, subtype="PCM_24")
            (d / (h + ".lab")).write_text(label)
        os.environ["MFA_ROOT_DIR"] = str(Path(name) / "tmp")
        g = base / "g2p" / (dictionary + ".zip")
        files = [
            base / "dictionary" / (dictionary + ".dict"),
            base / "acoustic" / (model + ".zip"),
        ]
        cmd = [
            "mfa",
            "align",
            "corpus",
            *files,
            "aligned",
            "--output_format",
            "json",
            "-j",
            "2",
        ]
        if g.exists():
            files.append(g)
            cmd += ["--g2p_model_path", g]
        deadline = metadata.get("deadline")
        if deadline:
            # A dropped SSH connection must not leave a remote job running.
            with subprocess.Popen(
                cmd, stdout=sys.stderr, start_new_session=True
            ) as proc:
                try:
                    proc.wait(timeout=max(0, deadline - time.time()))
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    raise
                if proc.returncode:
                    raise subprocess.CalledProcessError(proc.returncode, cmd)
        else:
            subprocess.run(cmd, stdout=sys.stderr, check=True)
        path = Path(name) / "tmp/corpus/corpus.db"
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            data = extract(db, metadata["items"])
        hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
        print(json.dumps([hashes, data]))


if __name__ == "__main__":
    main()
