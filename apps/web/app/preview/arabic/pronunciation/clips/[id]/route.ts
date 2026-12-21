import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { enabled, directory } from "../../files";

export async function GET(
  request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  if (!enabled || !/^[a-f0-9]{24}$/.test(id))
    return new Response(null, { status: 404 });
  const audio = await readFile(join(directory, id + ".mp3")).catch(() => null);
  if (!audio) return new Response(null, { status: 404 });
  const size = audio.length;
  const headers = new Headers({
    "Content-Type": "audio/mpeg",
    "Accept-Ranges": "bytes",
    "Cache-Control": "private, max-age=86400",
  });
  // Safari probes the first two bytes before requesting the full stream.
  const range = request.headers.get("range")?.match(/^bytes=(\d+)-(\d*)$/);
  const start = range ? Number(range[1]) : 0;
  const end = range?.[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
  if (start > end)
    return new Response(null, {
      status: 416,
      headers: { "Content-Range": "bytes */" + size },
    });
  if (range) headers.set("Content-Range", `bytes ${start}-${end}/${size}`);
  headers.set("Content-Length", String(end - start + 1));
  return new Response(new Uint8Array(audio.subarray(start, end + 1)), {
    status: range ? 206 : 200,
    headers,
  });
}
