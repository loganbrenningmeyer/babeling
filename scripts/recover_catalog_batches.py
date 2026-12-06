"""Cache cancelled Batch inputs and partial outputs using read-only API calls."""

from concurrent.futures import ThreadPoolExecutor

import build_catalog as build
from existing_catalog_backfill import OUTPUT
from catalog_backfill_runtime import require

RUN = build.ROOT / "work/catalog-parser-backfill-v2"
CACHE = RUN / "cancelled-batches"


def recover():
    states = build.read(OUTPUT / "cancellation-status.json")
    pending = {
        r["name"]: (p.parent.name, r)
        for p in (OUTPUT / "bundles").glob("*/pending.json")
        for r in build.read(p)
    }
    ids = {k for k, v in states.items() if v == "cancelled"}
    require(
        ids == set(pending), "Cancelled batch inventory differs from pending records"
    )
    CACHE.mkdir(parents=True, exist_ok=True)
    api = build.luna_translation.client()

    def fetch(job_id):
        slug, record = pending[job_id]
        job = api.batches.retrieve(job_id)
        require(
            job.status == "cancelled" and job.input_file_id == record["file_id"],
            f"{job_id}: batch identity changed",
        )
        if job.output_file_id:
            for name, file_id in (
                ("input", job.input_file_id),
                ("output", job.output_file_id),
            ):
                path = CACHE / f"{file_id}.{name}.jsonl"
                if not path.exists():
                    tmp = path.with_suffix(".tmp")
                    tmp.write_bytes(api.files.content(file_id).content)
                    tmp.replace(path)
        return dict(
            book=slug,
            job=job_id,
            input=job.input_file_id,
            output=job.output_file_id,
            completed=job.request_counts.completed,
        )

    with ThreadPoolExecutor(8) as pool:
        jobs = list(pool.map(fetch, sorted(ids)))
    build.save(CACHE / "index.json", jobs)
    print(
        len(jobs),
        "cancelled batches checked;",
        sum(bool(j["output"]) for j in jobs),
        "output files",
    )


if __name__ == "__main__":
    recover()
