# Font Hover for Local Pages

In the VS Code Integrated Browser, hold **Option** (Alt) over text to see the font families Chromium used to draw it. Release the key to dismiss the tooltip. If the element uses more than one font, the tooltip lists the families in order of glyph count.

Install the `.vsix` with **Extensions: Install from VSIX…**. Run **Preferences: Configure Runtime Arguments** and add `babeling-local.font-hover` to the `enable-proposed-api` array. Keep any extension IDs already in that array. Fully quit and reopen VS Code to apply the change.

For a single launch, fully quit VS Code first, then open the repository from a terminal outside VS Code.

```sh
code . --enable-proposed-api=babeling-local.font-hover
```

The extension runs on `localhost`, `127.0.0.1`, and `[::1]` HTTP or HTTPS pages in the Integrated Browser. It reads fonts for the text element under the pointer in the main document. Text baked into images or drawn on a canvas has no text element for the extension to query.

Package from this directory with `npx @vscode/vsce package --no-dependencies --allow-missing-repository --skip-license`.
