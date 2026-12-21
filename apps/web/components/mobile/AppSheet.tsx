"use client";

import { useRef, type ComponentProps, type PointerEvent } from "react";
import { DialogContent } from "@/components/ui/dialog";
import s from "./Mobile.module.css";

// Keep dragging separate from scrolling, selecting text and adjusting sliders.
export function AppSheet({ children, ...props }: ComponentProps<typeof DialogContent>) {
  const start = useRef<{ y: number; time: number } | null>(null);
  function finish(event: PointerEvent<HTMLDivElement>) {
    const sheet = event.currentTarget.parentElement;
    if (!sheet || !start.current) return;
    const dy = event.clientY - start.current.y;
    const speed = dy / Math.max(1, event.timeStamp - start.current.time);
    start.current = null;
    const close = sheet.querySelector<HTMLButtonElement>('[data-slot="dialog-close"]');
    const dismiss = close && event.type === "pointerup" && (dy > 90 || (dy > 30 && speed > .5));
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      sheet.animate([{ transform: sheet.style.transform }, { transform: dismiss ? "translateY(100%)" : "none" }],
        { duration: 175, easing: "ease-out" });
    }
    sheet.style.removeProperty("transform");
    if (dismiss) close.click();
  }
  return <DialogContent {...props} data-app-sheet="">
    <div className={s.grip} aria-hidden onPointerDown={event => {
      if (!event.isPrimary) return;
      event.currentTarget.setPointerCapture(event.pointerId);
      start.current = { y: event.clientY, time: event.timeStamp };
    }} onPointerMove={event => {
      const sheet = event.currentTarget.parentElement;
      if (!sheet || !start.current || !event.isPrimary) return;
      sheet.style.transform = `translateY(${Math.max(0, event.clientY - start.current.y)}px)`;
    }} onPointerUp={finish} onPointerCancel={finish}/>
    {children}
  </DialogContent>;
}
