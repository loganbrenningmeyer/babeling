export type RecentBook = {
  book: string;
  title: string;
  author: string | null;
  reading: string;
  reference: string;
  page: number;
  total: number;
};

const key = "babeling.localBooks.v1";

export function subscribeBooks(callback: () => void) {
  window.addEventListener("babeling:history", callback);
  return () => window.removeEventListener("babeling:history", callback);
}

export function bookSnapshot() {
  try { return localStorage.getItem(key) ?? "[]"; }
  catch { return "[]"; }
}

export function recentBooks(snapshot = bookSnapshot()): RecentBook[] {
  try {
    const records = JSON.parse(snapshot);
    if (Array.isArray(records)) return records.filter(r =>
      typeof r?.book === "string" && typeof r.title === "string" &&
      typeof r.reading === "string" && typeof r.reference === "string" &&
      Number.isSafeInteger(r.page) && r.page > 0 && r.total >= r.page
    );
  } catch { /* Private browsing may block storage. */ }
  return [];
}

export function storeBooks(books: RecentBook[]) {
  try {
    localStorage.setItem(key, JSON.stringify(books.slice(0, 12)));
    window.dispatchEvent(new Event("babeling:history"));
  } catch { return false; }
  return true;
}

export function rememberPage(next: RecentBook) {
  return storeBooks([next, ...recentBooks().filter(r => r.book !== next.book || r.reading !== next.reading || r.reference !== next.reference)]);
}
