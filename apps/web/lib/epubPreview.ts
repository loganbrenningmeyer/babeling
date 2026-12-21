import { BlobReader, BlobWriter, TextWriter, ZipReader, type FileEntry } from "@zip.js/zip.js/lib/zip-core-native.js";

const xmlLimit = 4 * 1024 * 1024;
const imageLimit = 16 * 1024 * 1024;

// Resolve EPUB resource URLs only against entries in this archive.
function archivePath(href: string | null, base = "") {
  if (!href) return "";
  const origin = "https://epub.invalid";
  const url = new URL(href, origin + "/" + base.split("/").map(encodeURIComponent).join("/"));
  return url.origin === origin ? decodeURIComponent(url.pathname.slice(1)) : "";
}

function elements(root: Document | Element, name: string) {
  return Array.from(root.getElementsByTagNameNS("*", name));
}

async function readXml(entry?: FileEntry) {
  if (!entry || entry.uncompressedSize > xmlLimit) return;
  const xml = await entry.getData(new TextWriter());
  return new DOMParser().parseFromString(xml, "application/xml");
}

async function readCover(opf: Document, packagePath: string, files: Map<string, FileEntry>) {
  const items = elements(opf, "item");
  const byPath = new Map(items.map(item => [archivePath(item.getAttribute("href"), packagePath), item]));
  const oldCoverId = elements(opf, "meta").find(meta => meta.getAttribute("name") === "cover")?.getAttribute("content");
  const declared = items.find(item => item.getAttribute("properties")?.split(/\s+/).includes("cover-image"))
    ?? items.find(item => oldCoverId && item.id === oldCoverId);
  const guide = elements(opf, "reference").find(ref => ref.getAttribute("type") === "cover");
  const firstId = elements(opf, "itemref")[0]?.getAttribute("idref");
  const firstPage = items.find(item => item.id === firstId);

  const candidates = [declared, guide, firstPage].filter(item => item !== undefined);
  for (const item of candidates) {
    let path = archivePath(item.getAttribute("href"), packagePath);
    let mime = byPath.get(path)?.getAttribute("media-type");
    if (mime === "application/xhtml+xml" || mime === "image/svg+xml") {
      const page = await readXml(files.get(path));
      if (!page) continue;
      const body = elements(page, "body")[0];
      if (item === firstPage && body?.textContent.trim()) continue;
      const img = elements(page, "img")[0] ?? elements(page, "image")[0];
      const href = img?.getAttribute("src") ?? img?.getAttribute("href")
        ?? img?.getAttributeNS("http://www.w3.org/1999/xlink", "href");
      if (href && !href.startsWith("data:")) {
        path = archivePath(href, path);
        mime = byPath.get(path)?.getAttribute("media-type");
      }
    }
    const entry = files.get(path);
    if (entry && mime?.startsWith("image/") && entry.uncompressedSize <= imageLimit) {
      return entry.getData(new BlobWriter(mime));
    }
  }
}

export async function readEpubPreview(file: File) {
  const reader = new ZipReader(new BlobReader(file), { useWebWorkers: false });
  try {
    const files = new Map<string, FileEntry>();
    for (const entry of await reader.getEntries()) {
      if (!entry.directory) files.set(entry.filename, entry);
    }
    const container = await readXml(files.get("META-INF/container.xml"));
    const path = container && elements(container, "rootfile")[0]?.getAttribute("full-path");
    const opf = path && await readXml(files.get(path));
    if (!opf) throw new Error("Missing EPUB package");

    const titles = Array.from(opf.getElementsByTagNameNS("http://purl.org/dc/elements/1.1/", "title"));
    const main = elements(opf, "meta").find(meta =>
      meta.getAttribute("property") === "title-type" && meta.textContent.trim() === "main");
    const title = (titles.find(el => el.id && "#" + el.id === main?.getAttribute("refines")) ?? titles[0])
      ?.textContent.replace(/\s+/g, " ").trim();

    const language = elements(opf, "language")[0]?.textContent.trim();
    // Without package metadata, sample a chapter away from the front matter.
    let sample = "";
    if (!language || language === "und") {
      const spine = elements(opf, "itemref");
      const id = spine[Math.floor(spine.length / 2)]?.getAttribute("idref");
      const item = elements(opf, "item").find(entry => entry.id === id);
      if (item) {
        const chapter = await readXml(files.get(archivePath(item.getAttribute("href"), path)));
        if (chapter) sample = elements(chapter, "body")[0]?.textContent.slice(0, 16384) ?? "";
      }
    }

    // Make the title available while the cover image is still decompressing.
    const cover = readCover(opf, path, files).finally(() => reader.close()).catch(() => undefined);
    return { title, language, sample, cover };
  } catch (error) {
    await reader.close();
    throw error;
  }
}
