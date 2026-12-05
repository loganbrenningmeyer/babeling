import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import styles from "./PassageLoading.module.css";

export function PassageIndicator({ kind, label }: {
  kind: "page" | "typing" | "alignment";
  label: string;
}) {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setVisible(true), 250);
    return () => window.clearTimeout(timer);
  }, []);
  if (!visible) return null;
  return (
    <div role="status" className={styles[kind]}>
      {kind === "typing" ? (
        <span aria-hidden="true" className={styles.dots}><i /><i /><i /></span>
      ) : <span aria-hidden="true" className={styles.ring} />}
      <span className={kind === "alignment" ? undefined : "sr-only"}>{label}</span>
    </div>
  );
}

// Keep the real spread mounted so visible artwork can decode during the saved-page lookup.
export function PassageReveal({ loading, checkingSaved, aligning, pageLabel, alignmentLabel, children }: {
  loading: boolean;
  checkingSaved: boolean;
  aligning: boolean;
  pageLabel: string;
  alignmentLabel: string;
  children: ReactNode;
}) {
  const content = useRef<HTMLDivElement>(null);
  const [imagesReady, setImagesReady] = useState(false);
  const [imageGraceElapsed, setImageGraceElapsed] = useState(false);
  useLayoutEffect(() => {
    if (loading || !content.current) return;
    const container = content.current;
    const viewport = container.getBoundingClientRect();
    const images = Array.from(container.querySelectorAll("img")).filter(image => {
      const rect = image.getBoundingClientRect();
      return rect.top < viewport.bottom && rect.bottom >= viewport.top;
    });
    let active = true;
    for (const image of images) image.loading = "eager";
    void Promise.allSettled(images.map(image => image.decode())).then(() => {
      if (active) setImagesReady(true);
    });
    const timeout = window.setTimeout(() => setImageGraceElapsed(true), 600);
    return () => { active = false; window.clearTimeout(timeout); };
  }, [loading]);

  const waiting = loading || checkingSaved || (!imagesReady && !imageGraceElapsed);
  return (
    <>
      <div ref={content} className="h-full" style={{ visibility: waiting ? "hidden" : undefined }} inert={waiting}>
        {children}
      </div>
      {waiting && <PassageIndicator kind="page" label={pageLabel} />}
      {!waiting && aligning && <PassageIndicator kind="alignment" label={alignmentLabel} />}
    </>
  );
}
