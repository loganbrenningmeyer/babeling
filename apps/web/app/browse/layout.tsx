import { AppUserProvider } from "@/components/AppUserProvider";

export default function BrowseLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <AppUserProvider>{children}</AppUserProvider>;
}
