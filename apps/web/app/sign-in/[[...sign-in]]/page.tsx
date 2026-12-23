import { SignIn } from "@clerk/nextjs";

// Keep Clerk's standalone sign-in route available alongside the modal entry point.
export default function Page() {
  return (
    <div className="flex justify-center px-4 py-12">
      <SignIn />
    </div>
  );
}
