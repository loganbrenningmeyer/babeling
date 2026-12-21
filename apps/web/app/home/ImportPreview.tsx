import Image from "next/image";
import { BookOpen, FileText, Image as Picture, Search } from "lucide-react";
import { useMessages } from "@/app/hooks/useMessages";
import styles from "./Home.module.css";

export function ImportPreview() {
  const m = useMessages();
  return <div className={styles.importGallery}>
    <figure>
      <div className={styles.sourceArt} aria-hidden="true">
        <div className={styles.coverFan}>
          {["frankenstein", "pride-and-prejudice", "alice-in-wonderland"].map(book =>
            <Image key={book} src={`/catalog-covers/${book}.webp`} width={56} height={82} alt="" />
          )}
          <Search size={36} />
        </div>
      </div>
      <figcaption><h3>{m.home.search}</h3><p>{m.home.searchHint}</p></figcaption>
    </figure>
    <figure>
      <div className={styles.sourceArt} aria-hidden="true">
        <div className={styles.fileStack}>
          <span><FileText />TXT</span><span><BookOpen />EPUB</span><span><Picture />PDF</span>
        </div>
      </div>
      <figcaption><h3>{m.home.upload}</h3><p>{m.home.uploadHint}</p></figcaption>
    </figure>
    <figure>
      <div className={styles.sourceArt} aria-hidden="true">
        <div className={styles.clippedPage} dir="ltr"><span lang="en">Alice was beginning to get very tired of <mark>sitting by her sister</mark> on the bank.</span></div>
      </div>
      <figcaption><h3>{m.home.paste}</h3><p>{m.home.pasteHint}</p></figcaption>
    </figure>
  </div>;
}
