import { EmptyLibrary, LibraryScreen } from "../../(protected)/library/LibraryScreen";

export const metadata = { title: "Empty Library preview · Babeling", robots: { index: false } };

export default function EmptyLibraryPreview() {
  return <LibraryScreen><EmptyLibrary /></LibraryScreen>;
}
