import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import styles from "./PassageLoading.module.css";

function useLoadingDelay() {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setVisible(true), 250);
    return () => window.clearTimeout(timer);
  }, []);
  return visible;
}

export function TypingIndicator({ label }: { label?: string }) {
  if (!useLoadingDelay()) return null;
  return (
    <div role={label ? "status" : undefined} aria-hidden={label ? undefined : true} className={styles.typing}>
      <span aria-hidden="true" className={styles.dots}><i /><i /><i /></span>
      {label && <span className="sr-only">{label}</span>}
    </div>
  );
}

function PassageStatus({ label }: { label: string }) {
  const visible = useLoadingDelay();
  return (
    <div role="status" className={visible ? styles.status : undefined}>
      {visible && <><span aria-hidden="true" className={styles.ring} /><span>{label}</span></>}
    </div>
  );
}

// Keep the real spread mounted so visible artwork can decode during the saved-page lookup.
export function PassageReveal({ loading, checkingSaved, loadingLabel, pageLabel, children }: {
  loading: boolean;
  checkingSaved: boolean;
  loadingLabel: string | null;
  pageLabel: string;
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
  const label = loadingLabel ?? (waiting ? pageLabel : null);
  return (
    <>
      <div ref={content} className="h-full" style={{ visibility: waiting ? "hidden" : undefined }} inert={waiting}>
        {children}
      </div>
      {label && <PassageStatus label={label} />}
    </>
  );
}
