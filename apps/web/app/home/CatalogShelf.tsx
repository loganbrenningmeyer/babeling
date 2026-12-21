"use client";

import { useEffect, useId, useRef } from "react";
import Image from "next/image";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { coverFraming } from "@/lib/coverFraming";
import readingGrid from "../components/ReadingGrid.module.css";
import { useMessages } from "@/app/hooks/useMessages";
import styles from "./Home.module.css";

export type ShelfBook = { id: string; title: string; cover: string };

const slideSpeed = .05;
const hoverSpeed = .035;

export function CatalogShelf({ books, signedIn }: { books: ShelfBook[]; signedIn: boolean }) {
  const m = useMessages();
  const headingId = useId();
  const viewport = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = viewport.current;
    const originals = element?.firstElementChild;
    if (!element || !originals) return;
    const shelf = element;

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const canHover = window.matchMedia("(any-hover: hover)");
    let visible = false;
    let groupWidth = originals.getBoundingClientRect().width;
    let frame = 0;
    let previousTime = 0;
    let position = shelf.scrollLeft;
    let speed = slideSpeed;

    const visibility = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      updateMotion();
    });
    const size = new ResizeObserver(([entry]) => {
      groupWidth = entry.borderBoxSize[0].inlineSize;
      updateMotion();
    });

    function move(time: number) {
      const elapsed = Math.min(time - (previousTime || time), 40);
      previousTime = time;
      if (shelf.querySelector(":focus-visible")) {
        position = shelf.scrollLeft;
      } else {
        // Use the same live hover state as the cover animation, including on first render.
        const targetSpeed = canHover.matches && shelf.matches(":hover") ? hoverSpeed : slideSpeed;
        speed += (targetSpeed - speed) * (1 - Math.exp(-elapsed / 90));
        position = (position + elapsed * speed) % groupWidth;
        shelf.scrollLeft = position;
      }
      frame = requestAnimationFrame(move);
    }

    function updateMotion() {
      cancelAnimationFrame(frame);
      position = shelf.scrollLeft;
      previousTime = 0;
      if (visible && !motion.matches && groupWidth > shelf.clientWidth) {
        frame = requestAnimationFrame(move);
      }
    }

    visibility.observe(shelf);
    size.observe(originals);
    motion.addEventListener("change", updateMotion);
    return () => {
      visibility.disconnect();
      size.disconnect();
      motion.removeEventListener("change", updateMotion);
      cancelAnimationFrame(frame);
    };
  }, []);

  const browseLabel = <>{m.home.browseBooks} <ArrowRight className="rtl:rotate-180" size={14} aria-hidden /></>;
  return <section className={styles.catalogSection} aria-labelledby={headingId}>
    <div className={`${readingGrid.pageGutter} ${styles.catalogGutter}`}>
      <header className={`${styles.catalogHeader} ${readingGrid.pageContent}`}>
        <h2 id={headingId}>{m.home.exploreCatalog}</h2>
        <Link href="/browse" className={styles.catalogLink}>{browseLabel}</Link>
      </header>
    </div>
    <div className={styles.catalogShelf} dir="ltr" ref={viewport}>
      {[false, true].map(repeat => (
        <ul className={styles.covers} key={String(repeat)} aria-hidden={repeat || undefined}>
          {books.map(({ id, title, cover }) => {
            const query = `?book=${encodeURIComponent(id)}`;
            const href = signedIn ? "/browse" + query : "/read/" + encodeURIComponent(id);
            const tabIndex = repeat ? -1 : undefined;
            const art = <Image src={cover} alt="" fill unoptimized style={coverFraming[id]} />;
            return <li key={id}>
              <Link href={href} aria-label={title} title={title} tabIndex={tabIndex}>{art}</Link>
            </li>;
          })}
        </ul>
      ))}
    </div>
  </section>;
}
