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

// The covers stand on a circle seen from slightly above, nearest at the front.
const radiusPerWidth = .86;  // Ring radius as a share of the shelf width.
const eyePerRadius = 1.15;  // Perspective distance. Smaller values warp more.
const edgeAngle = 1.31;     // Covers turned further than this (about 75°) are hidden.
const fadeAngle = .12;
const eyeHeight = 2.45;     // In cover widths above the books' feet. Higher curves more.
const headerGap = 10;       // Space between the header band and the book tops.

export function CatalogShelf({ books, signedIn }: { books: ShelfBook[]; signedIn: boolean }) {
  const m = useMessages();
  const headingId = useId();
  const viewport = useRef<HTMLDivElement>(null);
  const header = useRef<HTMLElement>(null);

  useEffect(() => {
    const element = viewport.current;
    const bar = header.current;
    const list = element?.firstElementChild as HTMLElement | null | undefined;
    if (!element || !list || !bar) return;
    const [band, border, middle] = Array.from(bar.querySelectorAll("svg[data-band] path"));
    const arrow = bar.querySelector("svg[data-band] tspan")!;
    const browse = bar.querySelector<HTMLElement>(":scope > a")!;
    const head = bar;
    const shelf = element;
    const ring = list;
    const items = Array.from(ring.children) as HTMLElement[];
    const count = items.length;

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const canHover = window.matchMedia("(any-hover: hover)");
    let visible = false;
    let frame = 0;
    let previousTime = 0;
    let position = 0; // Which book is at the front, counted in books.
    let speed = slideSpeed;
    let radius = 0;
    let step = 0;
    let spacing = 1;

    function place() {
      items.forEach((item, index) => {
        // Shortest way round from the front book, so the list loops.
        const offset = ((index - position + count / 2) % count + count) % count - count / 2;
        const angle = offset * step;
        const shown = Math.abs(angle) < edgeAngle;
        item.style.opacity = shown ? String(Math.min(1, (edgeAngle - Math.abs(angle)) / fadeAngle)) : "0";
        item.style.pointerEvents = shown ? "" : "none";
        if (!shown) return;
        item.style.zIndex = String(Math.round(1000 * Math.cos(angle)));
        item.style.transform = `translate3d(${radius * Math.sin(angle)}px, 0, ${radius * (Math.cos(angle) - 1)}px) rotateY(${angle}rad)`;
      });
    }

    // Curves the header band to match the tops of the books. The text stays flat.
    function bend(cover: number) {
      const eye = radius * eyePerRadius;
      const drop = (eyeHeight - 1.5) * cover - headerGap; // Band's lower edge, below the eye.
      const scaleAt = (angle: number) => eye / (eye + radius * (1 - Math.cos(angle)));
      // The ring angle seen x pixels from the middle.
      function angleAt(x: number) {
        let low = 0, high = edgeAngle;
        for (let i = 0; i < 20; i++) {
          const angle = (low + high) / 2;
          if (radius * Math.sin(angle) * scaleAt(angle) < Math.abs(x)) low = angle;
          else high = angle;
        }
        return Math.sign(x) * low;
      }
      head.dataset.curved = "";
      // Tuck the books up under the lowest point of the band.
      head.style.marginBlockEnd = `${headerGap + 1.5 * cover + 4 - ring.offsetHeight}px`;
      const width = head.clientWidth;
      // The band runs edge to edge, past the header's own margins.
      const reach = shelf.clientWidth / 2;
      const thickness = browse.offsetHeight;
      const edge = Array.from({ length: 61 }, (_, i) => {
        const x = reach * (i / 30 - 1);
        return [width / 2 + x, -drop * (1 - scaleAt(angleAt(x)))];
      });
      const trace = (points: number[][], lift: number) =>
        points.map(([x, y]) => `${x.toFixed(1)},${(y - lift).toFixed(2)}`).join(" L");
      band.setAttribute("d", `M${trace(edge, thickness)} L${trace([...edge].reverse(), 0)} Z`);
      border.setAttribute("d", `M${trace(edge, 0)}`);
      // The words run along the middle of the blue (the rim covers 2px), bending as it does.
      middle.setAttribute("d", `M${trace(edge, thickness / 2 + 1.5)}`);
      arrow.textContent = getComputedStyle(head).direction === "rtl" ? " ←" : " →";
    }

    function measure() {
      if (motion.matches) {
        ring.style.perspective = ring.style.perspectiveOrigin = "";
        delete head.dataset.curved;
        head.style.marginBlockEnd = "";
        items.forEach(item => item.removeAttribute("style"));
        return;
      }
      const cover = items[0].offsetWidth;
      radius = shelf.clientWidth * radiusPerWidth;
      spacing = cover * 1.08;
      // A short catalog spreads out to close the circle.
      step = Math.max(spacing / radius, 2 * Math.PI / count);
      ring.style.perspective = `${radius * eyePerRadius}px`;
      // The eye sits above the books, so the far sides rise.
      ring.style.perspectiveOrigin = `50% calc(100% - ${cover * eyeHeight + 4}px)`;
      place();
      bend(cover);
    }

    function move(time: number) {
      const elapsed = Math.min(time - (previousTime || time), 40);
      previousTime = time;
      if (!shelf.querySelector(":focus-visible")) {
        // Use the same live hover state as the cover animation, including on first render.
        const targetSpeed = canHover.matches && shelf.matches(":hover") ? hoverSpeed : slideSpeed;
        speed += (targetSpeed - speed) * (1 - Math.exp(-elapsed / 90));
        position = (position + elapsed * speed / spacing) % count;
        place();
      }
      frame = requestAnimationFrame(move);
    }

    function updateMotion() {
      cancelAnimationFrame(frame);
      previousTime = 0;
      measure();
      if (visible && !motion.matches) frame = requestAnimationFrame(move);
    }

    // Keyboard users turn the ring to whichever book they reach.
    function turnToFocus(event: FocusEvent) {
      const link = event.target as HTMLElement;
      const index = items.indexOf(link.parentElement as HTMLElement);
      if (motion.matches || index < 0 || !link.matches(":focus-visible")) return;
      position = index;
      place();
      shelf.scrollLeft = 0;
    }

    const visibility = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      updateMotion();
    });
    const size = new ResizeObserver(updateMotion);

    visibility.observe(shelf);
    size.observe(shelf);
    size.observe(items[0]);
    motion.addEventListener("change", updateMotion);
    shelf.addEventListener("focusin", turnToFocus);
    return () => {
      visibility.disconnect();
      size.disconnect();
      motion.removeEventListener("change", updateMotion);
      shelf.removeEventListener("focusin", turnToFocus);
      cancelAnimationFrame(frame);
    };
  }, []);

  return <section className={styles.catalogSection} aria-labelledby={headingId}>
    <div className={`${readingGrid.pageGutter} ${styles.catalogGutter}`}>
      <header className={`${styles.catalogHeader} ${readingGrid.pageContent}`} ref={header}>
        <h2 id={headingId} className="sr-only">{m.home.exploreCatalog}</h2>
        <Link href="/browse" className={styles.catalogLink}>
          {m.home.exploreCatalog} <ArrowRight className="rtl:rotate-180" size={14} aria-hidden />
          {/* Once the books form a ring, this band takes the place of the flat bar. */}
          <svg className={styles.catalogCurve} aria-hidden="true" data-band>
            <path />
            <path className={styles.catalogRim} />
            <path id={`${headingId}-middle`} fill="none" />
            <text dy=".35em" textAnchor="middle">
              <textPath href={`#${headingId}-middle`} startOffset="50%">{m.home.exploreCatalog}<tspan /></textPath>
            </text>
          </svg>
        </Link>
      </header>
    </div>
    <div className={styles.catalogShelf} dir="ltr" ref={viewport}>
      <ul className={styles.covers}>
        {books.map(({ id, title, cover }) => {
          const query = `?book=${encodeURIComponent(id)}`;
          const href = signedIn ? "/browse" + query : "/read/" + encodeURIComponent(id);
          const art = <Image src={cover} alt="" fill unoptimized style={coverFraming[id]} />;
          return <li key={id}>
            <Link href={href} aria-label={title} title={title}>{art}</Link>
          </li>;
        })}
      </ul>
    </div>
  </section>;
}
