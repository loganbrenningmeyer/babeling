"""Run local catalog scoring in an isolated worker process."""
from contextlib import contextmanager
import multiprocessing
import os


def catalog_scorer(backbone, checkpoint):
    from api.services.aligner import reader_alignment
    from api.services.binaryalign_model import score_page
    from babeling_nlp.align import Aligner
    from binaryalign.models.student import WordPairStudent

    aligner = Aligner(model_name=backbone, ckpt_path=str(checkpoint))
    if not isinstance(aligner.binaryalign.model, WordPairStudent):
        raise ValueError("Catalog repair requires a word-pair student checkpoint.")
    return lambda request: reader_alignment(request, score_page(aligner, request))


def _serve_scores(connection, backbone, checkpoint):
    from api.schemas.align import AlignRequest

    score = None
    while (payload := connection.recv()) is not None:
        try:
            if score is None:
                score = catalog_scorer(backbone, checkpoint)
            result = score(AlignRequest.model_validate(payload))
            connection.send((True, result.model_dump()))
        except Exception as exc:
            connection.send((False, f"{type(exc).__name__}: {exc}"))
    connection.close()
    # The worker only returns scores over the pipe. Exit before the native
    # torch/spaCy teardown can signal on macOS, after the parent has all results.
    os._exit(0)


@contextmanager
def local_score_worker(backbone, checkpoint):
    from api.schemas.align import AlignResponse

    context = multiprocessing.get_context("spawn")
    connection, remote = context.Pipe()
    worker = context.Process(target=_serve_scores, args=(remote, backbone, checkpoint), daemon=True)
    worker.start()
    remote.close()

    def score(request):
        try:
            connection.send(request.model_dump())
            ok, result = connection.recv()
        except (EOFError, BrokenPipeError) as exc:
            raise RuntimeError("The catalog alignment worker stopped before returning a score") from exc
        if not ok:
            raise RuntimeError(result)
        return AlignResponse.model_validate(result)

    try:
        yield score
    finally:
        if worker.is_alive():
            try:
                connection.send(None)
            except (EOFError, BrokenPipeError):
                pass
        connection.close()
        worker.join(timeout=5)
        if worker.is_alive():
            worker.terminate()
            worker.join()
        worker.close()
