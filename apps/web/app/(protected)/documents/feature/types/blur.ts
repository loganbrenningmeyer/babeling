// Choose how much of the help pane a click reveals or hides.
export const blurScopes = ["word", "sentence", "paragraph"] as const;
export type BlurMode = (typeof blurScopes)[number];

export const blurSettings = ["none", ...blurScopes] as const;
