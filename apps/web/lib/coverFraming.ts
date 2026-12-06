import type { CSSProperties } from "react";

// Browse and Library use a 2:3 frame. Give full-cover scans a matching
// backdrop when cropping would lose lettering or artwork on opposite edges.
export const coverFraming: Partial<Record<string, CSSProperties>> = {
  "alice-in-wonderland": { objectFit: "contain", backgroundColor: "#bba996" },
  candide: { objectFit: "contain", backgroundColor: "#e1c8aa" },
  "cyrano-de-bergerac": { objectPosition: "center top" },
  "dorian-gray": { objectFit: "contain", backgroundColor: "#544b4d" },
  "grimms-maerchen": { objectFit: "contain", backgroundColor: "#d0c2a7" },
  "jekyll-and-hyde": { objectFit: "contain", backgroundColor: "#fefbda" },
  "la-dame-aux-camelias": { objectFit: "contain", backgroundColor: "#ecd3a7" },
  "le-horla": { objectPosition: "right center" },
  "the-wonderful-wizard-of-oz": { objectFit: "contain", backgroundColor: "#79774d" },
  "treasure-island": { objectFit: "contain", backgroundColor: "#fbf5d7" },
  "una-donna": { objectPosition: "center top" },
  "vecchie-storie-d-amore": { objectFit: "contain", backgroundColor: "#e7c993" },
};
