import Image from "next/image";
import { BookOpen, FileText, Image as Picture, Search } from "lucide-react";
import styles from "./Home.module.css";

export function ImportPreview() {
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
      <figcaption><h3>Search</h3><p>Find a book in Project Gutenberg.</p></figcaption>
    </figure>
    <figure>
      <div className={styles.sourceArt} aria-hidden="true">
        <div className={styles.fileStack}>
          <span><FileText />TXT</span><span><BookOpen />EPUB</span><span><Picture />PDF</span>
        </div>
      </div>
      <figcaption><h3>Upload</h3><p>Bring a TXT, EPUB, or PDF file.</p></figcaption>
    </figure>
    <figure>
      <div className={styles.sourceArt} aria-hidden="true">
        <div className={styles.clippedPage}><span>Alice was beginning to get very tired of <mark>sitting by her sister</mark> on the bank.</span></div>
      </div>
      <figcaption><h3>Paste</h3><p>Start with a passage you’ve copied.</p></figcaption>
    </figure>
  </div>;
}
