import { SignIn } from "@clerk/nextjs";

// Keep Clerk's standalone sign-in route available alongside the modal entry point.
export default function Page() {
  return <SignIn />;
}
