import { auth } from "@clerk/nextjs/server";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { isBabelingApp } from "@/lib/isBabelingApp";
import { GuestShelf, GuestVocabulary } from "@/components/mobile/GuestTabs";
import { homeExcerpt } from "@/app/home/excerpt";

export default async function Page({ params }: { params: Promise<{ tab: string }> }) {
  const { tab } = await params;
  if (tab !== "library" && tab !== "vocabulary") notFound();
  if (!isBabelingApp(await headers())) redirect("/browse");
  if ((await auth()).userId) redirect("/" + tab);
  return tab === "library" ? <GuestShelf /> : <GuestVocabulary excerpt={homeExcerpt} />;
}
