import Link from "next/link";
import { SignUpButton } from "@clerk/nextjs";
import { ArrowRight } from "lucide-react";
import { useMessages } from "@/app/hooks/useMessages";
import styles from "./Home.module.css";

export function ReadingActions({ signedIn }: { signedIn: boolean }) {
  const m = useMessages();
  function action(label: string, ownText = false) {
    const href = ownText ? "/browse?input=find" : "/browse";
    const className = `${ownText ? styles.secondary : styles.primary} type-ui-action`;
    const content = <>{label}{!ownText && <ArrowRight className="rtl:rotate-180" size={17} aria-hidden />}</>;
    if (signedIn || !ownText) return <Link href={href} className={className}>{content}</Link>;
    return (
      <SignUpButton mode="modal" signInForceRedirectUrl={href}
        forceRedirectUrl={href}>
        <button className={className}>{content}</button>
      </SignUpButton>
    );
  }
  return <div className={styles.actions}>{action(m.home.findBook)}{action(m.home.ownText, true)}</div>;
}
