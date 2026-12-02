import { SignUp } from "@clerk/nextjs";

// The catch-all route lets Clerk handle multi-step sign-up paths.
export default function Page() {
  return <SignUp />;
}
