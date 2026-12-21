"use client";
import { MobileSignInButton } from "@/components/mobile/PhoneSignIn";

import { HeaderActions } from "./AccountSheet";
import { useSyncExternalStore } from "react";
import Link from "next/link";
import Image from "next/image";

import { ArrowRight, ChevronRight, X } from "lucide-react";
import { LanguagePair } from "@/app/components/LanguagePair";
import { useMessages } from "@/app/hooks/useMessages";
import { ReviewPreview } from "@/app/home/ReviewPreview";
import { makeReviewWords } from "@/app/home/reviewWords";
import type { homeExcerpt } from "@/app/home/excerpt";
import preview from "@/app/home/PreviewColors.module.css";
import { recentBooks, storeBooks, bookSnapshot, subscribeBooks } from "./recent";
import s from "./GuestTabs.module.css";

function SignIn({ href }: { href: string }) {
  const m = useMessages();
  return <MobileSignInButton mode="modal" forceRedirectUrl={href} signUpForceRedirectUrl="/reading-setup">
    <button className={s.signIn}>{m.nav.signIn} <ChevronRight className="rtl:scale-x-[-1]" size={16} /></button>
  </MobileSignInButton>;
}

export function GuestShelf() {
  const m = useMessages();
  const books = recentBooks(useSyncExternalStore(subscribeBooks, bookSnapshot, () => "[]"));
  const remove = (index: number) => {
    const next = books.filter((_, i) => index !== i);
    storeBooks(next);
  };
  return <section className={s.page}>
    <header><h1>{m.nav.library}</h1><HeaderActions /></header>
    {books.length ? <>
      <h2>{m.library.continueReading}</h2>
      {books.map((book, i) => {
        const slug = encodeURIComponent(book.book);
        const params = new URLSearchParams({ reading: book.reading, reference: book.reference, page: String(book.page) });
        return <div key={slug + params} className={s.item}>
          <Link href={`/read/${slug}?${params}`}>
            <Image unoptimized alt="" width={86} height={129} src={`/api/catalog/${slug}/cover`} />
            <div>
              <LanguagePair reading={book.reading} reference={book.reference} compact />
              <h3 dir="auto">{book.title}</h3>
              <p dir="auto">{book.author}</p>
              <progress aria-label={m.library.progress} max={book.total} value={book.page} />
              <small>{m.library.pageAbbrev} {book.page} {m.library.of} {book.total}</small>
            </div>
          </Link>
          <button aria-label={m.library.deleteFromLibrary + " · " + book.title} onClick={() => remove(i)}><X size={17} /></button>
        </div>;
      })}
    </> : <div className={s.empty}>
      <div className={s.covers} aria-hidden>
        {["candide", "alice-in-wonderland", "arsene-lupin-gentleman-cambrioleur"].map(id =>
          <Image key={id} alt="" width={112} height={168} src={`/catalog-covers/${id}.webp`} unoptimized />)}
      </div>
      <h2>{m.home.findBook}</h2>
      <p>{m.library.empty}</p>
    </div>}
    <Link replace className={s.browse} href="/browse">{m.browse.browseCatalog}<ArrowRight className="rtl:scale-x-[-1]" size={19}/></Link>
    <SignIn href="/library"/>
  </section>;
}

export function GuestVocabulary({ excerpt }: { excerpt: typeof homeExcerpt }) {
  const m = useMessages();
  return <section className={s.page}>
    <header><h1>{m.library.glossary}</h1><HeaderActions /></header>
    <div className={s.intro}>
      <p>{m.vocabulary.empty}</p>
      <SignIn href="/vocabulary" />
    </div>
    <div className={`${s.review} ${preview.colors}`}>
      <h2>{m.home.examples}</h2>
      <ReviewPreview words={makeReviewWords(excerpt)} visible />
    </div>
  </section>;
}
