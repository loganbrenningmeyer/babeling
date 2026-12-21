# Babeling for iPhone

## Hosted iPhone build

Release uses `www.babeling.app`. For a hosted Debug build set `BABELING_BETA_HOST = www.babeling.app` in the ignored `ios/local.xcconfig` with the development team. Remove the override to test on LAN. The older babeling-beta Vercel project uses development Clerk and cannot authenticate to the production API.

The app opens a private ASWebAuthenticationSession for sign-in. The web view keeps the verifier in memory and sends its SHA-256 challenge to the browser. After explicit approval the browser returns an encrypted one-use Clerk ticket through the session callback. The exchange requires the verifier and expires after 60 seconds. Keep the Clerk secret on Vercel. The production Clerk JWT template must be named `backend` with audience `babeling-api`. Railway verifies against `https://clerk.babeling.app` and its JWKS.

Test cancellation, retry, Google sign-in, library access, relaunch and sign-out. Rebuild after running sync whenever the Capacitor user agent changes. Changing the production hostname also requires updating the web handoff origin checks and native login URL.

## Run locally

1. For tester sessions run `npm --prefix apps/web run tester` from the repository root with port 3000 free and the local API URL set to http://127.0.0.1:8000 (or your configured API port). This builds the production UI and starts Next and Python. Use `npm run dev` only for development sessions where the Next diagnostic overlay is expected. Keep the Mac awake and on the same Wi-Fi as the phone. Only Next needs to be reachable on port 3000. Python can listen on loopback.
2. In `apps/mobile`, run `npm ci` and `npm run sync`. Repeat sync after changing Capacitor config, plugins or the bundled connection screen.
3. Create the ignored file `ios/local.xcconfig` with the settings below. Use the output of `scutil --get LocalHostName` plus `.local` for the Mac. Get the exact development Clerk host from the web app's Clerk script URL. Use your Apple development team ID. Keep keys out of this file.

```xcconfig
BABELING_HOST = my-mac.local
BABELING_CLERK_HOST = my-instance.clerk.accounts.dev
DEVELOPMENT_TEAM = YOURTEAMID
```

4. Run `npm run open`, select the App scheme and your iPhone, then Run. Allow automatic signing and trust your development profile on the phone if prompted. Allow Local Network access. A free profile needs periodic reinstallation from Xcode.
5. For a simulator, omit the team. The host defaults to localhost. Keep the Clerk host configured so the development handshake stays in the web view.

## Smoke test

Open Browse and a prepared book. Tap a reading word to check both highlights, then tap again or tap away to restore blur. Hold a reading word for its definition. Check blur, audio, sign-in, a small file import and reading position after reopening. The LAN route for uploads supports up to 10 MiB including form data. If the connection screen appears, verify the Mac's URL in Safari on the phone, check Local Network permission, then tap Try again.

## App navigation

Capacitor appends `BabelingApp/2` to the user agent. Next uses it to render the app layout from the initial request. This is a presentation choice only. The Clerk middleware and server routes still enforce authorization. The simulator and phone must be rebuilt after changes to the native user agent or Swift bridge.

- The app starts on Browse for guests and Library for signed-in users. Tap the active tab to scroll to the top.
- The guest Library remembers the latest 12 public editions on this device, with page and language pair. The × removes an entry. No private text is saved in this list. Guest Vocabulary has practice cards with prerecorded audio.
- Select a title, choose languages, and open it. Tap the title for contents or Aa for reading settings. Drag the top handle down to close a sheet. Swipe inside the passage to turn pages. The left edge is reserved for system navigation.
- The web UI lives under `apps/web/components/mobile` and the existing feature components. The iOS controller handles safe-area colors, system back gestures and selection feedback. It only accepts control messages from the configured app origin.
