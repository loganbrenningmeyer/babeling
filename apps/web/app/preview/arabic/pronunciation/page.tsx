import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { notFound } from "next/navigation";
import { enabled, directory } from "./files";
import Lab from "./Lab";

export const metadata = {
  title: "Arabic pronunciation · Babeling",
  robots: { index: false },
};
export const dynamic = "force-dynamic";

export default async function Page() {
  if (!enabled) notFound();
  const data = await readFile(join(directory, "index.json"), "utf8").catch(
    () => null
  );
  if (!data)
    return (
      <p className="p-8">
        The local audio collection is missing. See docs/arabic-beta.txt to build
        it.
      </p>
    );
  return <Lab cases={JSON.parse(data)} />;
}
