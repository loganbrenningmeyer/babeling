import Image from "next/image";
import { ArrowDownRight } from "lucide-react";
import styles from "./PrintRoom.module.css";

type Props = {
  language: string;
  label: string;
  jackets: { id: string; cover: string | null; title: string }[];
  onBrowse: () => void;
};

export function PrintRoomPoster({ language, label, jackets, onBrowse }: Props) {
  return (
    <section className={styles.broadside} aria-labelledby="print-feature-title">
      <div className={styles.posterField} aria-hidden="true" />
      <div className={styles.sun} aria-hidden="true" />
      <div className={styles.stripe} aria-hidden="true" />
      <div className={styles.featureText}>
        <p className={styles.kicker}>{label}</p>
        <h2 id="print-feature-title">
          {language}
          <br />
          <i>originals</i>
        </h2>
        <button
          type="button"
          onClick={onBrowse}
          className={styles.collectionLink}
        >
          Browse the collection <ArrowDownRight aria-hidden="true" size={18} />
        </button>
      </div>
      <div className={styles.posterArt} aria-hidden="true">
        {jackets.map((book) => (
          <span key={book.id} className={styles.posterBook}>
            {book.cover ? (
              <Image
                fill
                src={book.cover}
                alt=""
                sizes="(max-width: 650px) 32vw, 230px"
                priority
                unoptimized
              />
            ) : (
              <span className="flex h-full items-end bg-deep-blue p-3 font-serif text-lg text-paper sm:p-5 sm:text-3xl">
                {book.title}
              </span>
            )}
          </span>
        ))}
      </div>
    </section>
  );
}
