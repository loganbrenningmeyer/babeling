import Link from "next/link";
import { SignUpButton } from "@clerk/nextjs";
import { ArrowRight } from "lucide-react";
import styles from "./Home.module.css";

export function ReadingActions({ signedIn }: { signedIn: boolean }) {
  function action(label: string, ownText = false) {
    const href = ownText ? "/browse?input=find" : "/browse";
    const className = `${ownText ? styles.secondary : styles.primary} type-ui-action`;
    const content = <>{label}{!ownText && <ArrowRight size={17} aria-hidden />}</>;
    if (signedIn || !ownText) return <Link href={href} className={className}>{content}</Link>;
    return (
      <SignUpButton mode="modal" signInForceRedirectUrl={href}
        forceRedirectUrl={href}>
        <button className={className}>{content}</button>
      </SignUpButton>
    );
  }
  return <div className={styles.actions}>{action("Find a book")}{action("Bring your own text", true)}</div>;
}
