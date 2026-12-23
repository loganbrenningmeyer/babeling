// Shared styling for every Clerk component. Colors use the app's CSS variables,
// so light and dark mode follow automatically.
// Removing Clerk's button shadows also removes its focus ring, so draw our own.
const focusRing = {
  outline: "2px solid var(--index-blue) !important",
  outlineOffset: "2px",
};

export const clerkAppearance = {
  variables: {
    colorBackground: "var(--card)",
    colorForeground: "var(--foreground)",
    colorMutedForeground: "var(--muted-foreground)",
    colorPrimary: "var(--foreground)",
    colorPrimaryForeground: "var(--background)",
    colorInput: "var(--background)",
    colorInputForeground: "var(--foreground)",
    colorNeutral: "var(--foreground)",
    colorDanger: "var(--destructive)",
    borderRadius: "0",
    fontFamily: "var(--font-sans)",
    fontFamilyButtons: "var(--font-mono)",
  },
  elements: {
    cardBox: { border: "1px solid var(--border-strong)", boxShadow: "none" },
    headerTitle: { fontFamily: "var(--font-serif)", fontSize: "1.75rem" },
    formButtonPrimary: {
      boxShadow: "none",
      backgroundImage: "none",
      "&::after": { display: "none" },
      "&:focus-visible": focusRing,
    },
    // Clerk's variant selectors outrank these two, so they need !important.
    socialButtonsBlockButton: {
      border: "1px solid var(--border-strong) !important",
      boxShadow: "none !important",
      "&:focus-visible": focusRing,
    },
    socialButtonsBlockButtonText: { color: "var(--foreground)" },
    buttonArrowIcon: { display: "none" },
    footer: { background: "var(--card)" },
  },
};
