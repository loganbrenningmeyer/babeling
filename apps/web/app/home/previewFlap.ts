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

// Cubic Hermite easing keeps the turn moving between pages and settles
// only at the destination. A small initial velocity gives clicks a quick lift.
function flipProgress(time: number, step: number, steps: number) {
  const lift = step === 0 ? .4 : .65;
  const landing = step === steps - 1 ? 0 : .65;
  return time * time * (3 - 2 * time)
    + time * (1 - time) * (lift * (1 - time) - landing * time);
}

function placeSnapshot(parent: HTMLElement, { snapshot, scrollTop }: FrameSnapshot) {
  const copy = snapshot.cloneNode(true) as HTMLDivElement;
  parent.prepend(copy);
  const pane = copy.querySelector<HTMLDivElement>(`.${styles.pane}`);
  if (pane) pane.scrollTop = scrollTop;
  return copy;
}

export function playPreviewFold(
  layer: HTMLDivElement,
  snapshots: FrameSnapshot[],
  direction: TurnDirection,
  onComplete: () => void,
) {
  // Keep the snapshot sequence in reading order and mirror only the hinge.
  const turn = layer.matches(":dir(rtl)") ? -direction : direction;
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
  fold.dataset.flip = turn > 0 ? "left" : "right";
  hinge.append(front, back);
  fold.append(still, hinge, piece(styles.foldCrease));
  layer.append(fold);

  let activeStep = -1;
  let copies: HTMLDivElement[] = [];
  function showStep(step: number) {
    const outgoing = snapshots[step];
    const incoming = snapshots[step + 1];
    for (const copy of copies) copy.remove();
    copies = [
      placeSnapshot(fold, incoming),
      placeSnapshot(still, outgoing),
      placeSnapshot(front, outgoing),
      placeSnapshot(back, incoming),
    ];
    activeStep = step;
  }

  function draw(time: number) {
    const value = flipProgress(time, activeStep, steps);
    const creaseReveal = Math.min(1, time / .22);
    hinge.style.transform = `rotateY(${-turn * value * 180}deg)`;
    // WebKit can paint the clipped rear face through the front of the flap.
    front.style.visibility = value < .5 ? "visible" : "hidden";
    back.style.visibility = value < .5 ? "hidden" : "visible";
    fold.style.setProperty("--fold-shade", String(.24 * Math.sin(value * Math.PI)));
    fold.style.setProperty("--fold-crease", String(Math.min(1, value * 12, (1 - value) * 12)));
    fold.style.setProperty("--fold-crease-length", String(1 - (1 - creaseReveal) ** 2));
  }

  // Use one clock so frame delays don't accumulate between turns.
  const steps = snapshots.length - 1;
  const duration = 410 + 170 * (steps - 1);
  const start = performance.now();
  const advance = (now: number) => {
    const time = Math.max(0, Math.min(1, (now - start) / duration));
    const step = Math.min(steps - 1, Math.floor(time * steps));
    if (step !== activeStep) showStep(step);
    draw(time * steps - step);
    if (time < 1) frame = requestAnimationFrame(advance);
    else onComplete();
  };
  showStep(0);
  draw(0);
  let frame = requestAnimationFrame(advance);
  return () => {
    cancelAnimationFrame(frame);
    fold.remove();
  };
}
