import { auth } from "@clerk/nextjs/server";
import { Homepage } from "../../home/Homepage";

export const metadata = { title: "Babeling · Preview study", robots: { index: false } };

export default async function FocusDemo() {
  const { userId } = await auth();
  return <Homepage signedIn={!!userId} />;
}
