"""Terminal and log views of a parallel catalog build."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from threading import Event, Lock, Thread
import time

from rich.console import Console, Group
from rich.live import Live
from rich.table import Table
from rich.text import Text

from build_catalog import edition_path, save


def elapsed(started):
    return str(timedelta(seconds=int(time.monotonic() - started)))


@dataclass
class BookProgress:
    translation_total: int
    alignment_total: int
    translations: set
    aligned: int
    complete: bool
    batches: dict = field(default_factory=dict)
    aligning: int = 0
    phase: str = ""
    last_poll: float = 0
    activity: float = field(default_factory=time.time)


class CatalogProgress:
    def __init__(self, books, started, console=None):
        self.started = started
        self.console = console or Console(highlight=False)
        self.lock = Lock()
        self.books = {}
        self.last_snapshots = {}
        for book in books:
            pages = range(len(book.requests))
            pairs = book.manifest["pairs"]
            translated = {(i, lang) for i in pages for lang in book.prompts
                          if edition_path(book.out, i, lang).is_file()}
            aligned = sum(edition_path(book.out, i, f"{src}-{tgt}").is_file()
                          for i in pages for src, tgt in pairs)
            translation_total = len(pages) * len(book.prompts)
            alignment_total = len(pages) * len(pairs)
            finished = (len(translated) == translation_total and aligned == alignment_total
                        and (book.out / "complete.json").is_file())
            self.books[book.out] = BookProgress(
                translation_total, alignment_total, translated, aligned, finished,
                {job["name"]: (0, len(job["keys"])) for job in book.pending},
            )

    def batch_active(self, book, name, completed, size, *, polled=False):
        with self.lock:
            row = self.books[book.out]
            if row.batches.get(name) != (completed, size):
                row.activity = time.time()
            row.batches[name] = (completed, size)
            if polled:
                row.last_poll = time.time()

    def batch_collecting(self, book, name):
        with self.lock:
            row = self.books[book.out]
            row.batches.pop(name, None)
            row.last_poll = row.activity = time.time()
            row.phase = "Collecting"

    def phase(self, book, phase):
        with self.lock:
            row = self.books[book.out]
            row.phase = phase
            row.activity = time.time()

    def page_event(self, book, event, i, lang):
        with self.lock:
            row = self.books[book.out]
            row.phase = f"{event} {i+1} {lang}"
            if event == "Accepted":
                row.translations.add((i, lang))
            row.activity = time.time()

    def alignment_started(self, book):
        with self.lock:
            self.books[book.out].aligning += 1
            self.books[book.out].activity = time.time()

    def batch_collected(self, book, record):
        saved = [(i, lang) for i, lang in record["keys"] if edition_path(book.out, i, lang).is_file()]
        with self.lock:
            row = self.books[book.out]
            row.translations.update(saved)
            row.batches.pop(record["name"], None)

    def alignment_saved(self, book):
        with self.lock:
            row = self.books[book.out]
            row.aligned += 1
            row.activity = time.time()

    def alignment_ended(self, book):
        with self.lock:
            self.books[book.out].aligning -= 1

    def write_snapshots(self):
        now = time.time()
        with self.lock:
            snapshots = {}
            for path, row in self.books.items():
                snapshots[path] = dict(translated=len(row.translations), total=row.translation_total,
                    aligned=row.aligned, align_total=row.alignment_total, complete=row.complete,
                    batch_done=sum(n for n, _ in row.batches.values()),
                    batch_size=sum(n for _, n in row.batches.values()), aligning=row.aligning,
                    phase=row.phase, last_poll=row.last_poll, activity=row.activity)
        for path, snapshot in snapshots.items():
            previous, written = self.last_snapshots.get(path, (None, 0))
            if snapshot != previous or now - written >= 10:
                save(path / ".watch-progress.json", dict(snapshot, heartbeat=now))
                self.last_snapshots[path] = snapshot, now

    def book_finished(self, book):
        with self.lock:
            self.books[book.out].complete = True

    def render(self):
        table = Table(box=None, padding=(0, 1), pad_edge=False)
        for column in ("Book", "Translated", "Aligned", "Active batch¹", "Stage"):
            table.add_column(column)
        with self.lock:
            rows = self.books.values()
            for path, row in self.books.items():
                if row.complete:
                    stage = "Complete"
                elif len(row.translations) == row.translation_total:
                    stage = "Aligning"
                else:
                    stage = "Translating" if row.batches else "Waiting"
                completed = sum(count for count, _ in row.batches.values())
                submitted = sum(size for _, size in row.batches.values())
                table.add_row(path.name, f"{len(row.translations)}/{row.translation_total}",
                              f"{row.aligned}/{row.alignment_total}",
                              f"{completed}/{submitted}" if submitted else "–", stage)
            summary = (f"Elapsed {elapsed(self.started)}   Books {sum(r.complete for r in rows)}/{len(self.books)}"
                       f"   Translated {sum(len(r.translations) for r in rows):,}/{sum(r.translation_total for r in rows):,}"
                       f"   Aligned {sum(r.aligned for r in rows):,}/{sum(r.alignment_total for r in rows):,}")
        return Group(Text(summary, style="bold"), table,
                     Text("¹ Requests completed in active batches, as of the last poll.", style="dim"))

    @contextmanager
    def display(self):
        stopped = Event()
        terminal = self.console.is_terminal and self.console.height >= len(self.books) + 4

        def refresh():
            last_log = time.monotonic()
            while not stopped.wait(1):
                self.write_snapshots()
                if not terminal and time.monotonic() - last_log >= 30:
                    self.console.print(self.render())
                    last_log = time.monotonic()

        self.write_snapshots()
        thread = Thread(target=refresh, daemon=True)
        thread.start()
        try:
            if terminal:
                with Live(console=self.console, get_renderable=self.render, refresh_per_second=1):
                    yield
            else:
                self.console.print(self.render())
                yield
        finally:
            stopped.set()
            thread.join()
            self.write_snapshots()
            if not terminal:
                self.console.print(self.render())
