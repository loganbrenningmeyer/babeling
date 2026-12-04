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

from build_catalog import edition_path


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


class CatalogProgress:
    def __init__(self, books, started, console=None):
        self.started = started
        self.console = console or Console(highlight=False)
        self.lock = Lock()
        self.books = {}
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

    def batch_active(self, book, name, completed, size):
        with self.lock:
            self.books[book.out].batches[name] = (completed, size)

    def batch_collected(self, book, record):
        saved = [(i, lang) for i, lang in record["keys"] if edition_path(book.out, i, lang).is_file()]
        with self.lock:
            row = self.books[book.out]
            row.translations.update(saved)
            row.batches.pop(record["name"], None)

    def alignment_saved(self, book):
        with self.lock:
            self.books[book.out].aligned += 1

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
        if self.console.is_terminal and self.console.height >= len(self.books) + 4:
            with Live(console=self.console, get_renderable=self.render, refresh_per_second=1):
                yield
            return
        # Plain snapshots also keep every book readable in short terminals and redirected logs.
        stopped = Event()

        def refresh():
            while not stopped.wait(30):
                self.console.print(self.render())

        self.console.print(self.render())
        thread = Thread(target=refresh, daemon=True)
        thread.start()
        try:
            yield
        finally:
            stopped.set()
            thread.join()
            self.console.print(self.render())
