import styles from "./Home.module.css";

export function capturePreviewFrame(frame: HTMLDivElement, pane: HTMLDivElement, index: number, scrollTop = pane.scrollTop) {
  const slide = pane.children[index];
  const header = frame.querySelector<HTMLElement>(`[data-preview-header="${index}"]`);
  const footer = frame.querySelector(`.${styles.previewFooter}`);
  if (!(slide instanceof HTMLElement) || !header || !footer) return null;

  const { width, height } = frame.getBoundingClientRect();
  const snapshot = frame.cloneNode(false) as HTMLDivElement;
  snapshot.classList.add(styles.foldSnapshot);
  snapshot.style.width = `${width}px`;
  snapshot.style.height = `${height}px`;

  // Copy the frame with one example and leave out the native wheel track.
  const heading = header.cloneNode(true) as HTMLElement;
  heading.hidden = false;
  const body = pane.cloneNode(false) as HTMLDivElement;
  const copy = slide.cloneNode(true) as HTMLElement;
  copy.dataset.active = "true";
  body.append(copy);
  snapshot.append(heading, body, footer.cloneNode(true));
  snapshot.querySelectorAll("[id]").forEach(node => node.removeAttribute("id"));
  return { snapshot, scrollTop };
}

type FrameSnapshot = NonNullable<ReturnType<typeof capturePreviewFrame>>;
export type TurnDirection = 1 | -1;

const landing = .76;

function flipProgress(time: number) {
  const liftEnd = .12;
  const rebound = .87;
  const lift = .05;
  const recoil = .015;
  if (time < liftEnd) return lift * (1 - (1 - time / liftEnd) ** 2);
  if (time < landing) return lift + (1 - lift) * ((time - liftEnd) / (landing - liftEnd)) ** 2;
  if (time < rebound) return 1 - recoil * (1 - (1 - (time - landing) / (rebound - landing)) ** 2);
  return 1 - recoil + recoil * ((time - rebound) / (1 - rebound)) ** 2.5;
}

function placeSnapshot(parent: HTMLElement, { snapshot, scrollTop }: FrameSnapshot) {
  const copy = snapshot.cloneNode(true) as HTMLDivElement;
  parent.prepend(copy);
  const pane = copy.querySelector<HTMLDivElement>(`.${styles.pane}`);
  if (pane) pane.scrollTop = scrollTop;
}

export function playPreviewFold(
  layer: HTMLDivElement,
  outgoing: FrameSnapshot,
  incoming: FrameSnapshot,
  direction: TurnDirection,
  onProgress: (progress: number) => void,
  onComplete: () => void,
) {
  function piece(className: string) {
    const element = document.createElement("div");
    element.className = className;
    return element;
  }

  const fold = piece(styles.fold);
  const hinge = piece(styles.foldHinge);
  const back = piece(styles.foldBack);
  const front = piece(styles.foldFront);
  const still = piece(styles.foldStill);
  fold.dataset.flip = direction > 0 ? "left" : "right";
  hinge.append(front, back);
  fold.append(still, hinge, piece(styles.foldCrease));
  layer.append(fold);

  placeSnapshot(fold, incoming);
  placeSnapshot(still, outgoing);
  placeSnapshot(front, outgoing);
  placeSnapshot(back, incoming);

  function draw(time: number) {
    const value = flipProgress(time);
    const creaseReveal = Math.min(1, time / .22);
    hinge.style.transform = `rotateY(${-direction * value * 180}deg)`;
    // WebKit can paint the clipped rear face through the front of the flap.
    front.style.visibility = value < .5 ? "visible" : "hidden";
    back.style.visibility = value < .5 ? "hidden" : "visible";
    fold.style.setProperty("--fold-shade", String(.35 * Math.sin(value * Math.PI)));
    fold.style.setProperty("--fold-crease", String(Math.min(1, value * 12, (1 - value) * 12)));
    fold.style.setProperty("--fold-crease-length", String(1 - (1 - creaseReveal) ** 2));
    onProgress(value);
  }

  const duration = 640;
  const start = performance.now();
  const advance = (now: number) => {
    const time = Math.max(0, Math.min(1, (now - start) / duration));
    draw(time);
    if (time < 1) frame = requestAnimationFrame(advance);
    else onComplete();
  };
  draw(0);
  let frame = requestAnimationFrame(advance);
  return () => {
    cancelAnimationFrame(frame);
    fold.remove();
  };
}
