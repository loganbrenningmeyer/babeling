"use client";

import Image from "next/image";
import { useMessages } from "@/app/hooks/useMessages";
import { ReadingActions } from "./ReadingActions";
import styles from "./Home.module.css";

export function HomeIntro({ signedIn }: { signedIn: boolean }) {
  const m = useMessages().home;
  return <header className={styles.opener}>
    <h1 className="type-display">{m.headline}<br /><em>{m.tagline}</em></h1>
    <p className="type-ui-lead">{m.lead}</p>
    <figure>
      <Image src="/home/tower-of-babel.png" alt={m.tower}
        width={960} height={688} sizes="(max-width: 767px) 115vw, (max-width: 900px) 160px, 440px" priority />
    </figure>
    <ReadingActions signedIn={signedIn} />
  </header>;
}
