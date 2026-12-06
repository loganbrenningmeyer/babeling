import { useUserPreferences } from "@/components/UserPreferencesProvider";

export { pageStyles, type ReaderPageStyle, type ReaderPageStylePreference } from "@/lib/appearance";

export function useReaderPageStyle() {
  const { readerStyle, setReaderStyle } = useUserPreferences();
  return {
    pageStyle: readerStyle === "followApp" ? undefined : readerStyle,
    preference: readerStyle,
    choosePageStyle: setReaderStyle,
  };
}
