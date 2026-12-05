# SEB device compatibility and local testing

The intended device coverage follows the official SEB clients: Windows, macOS and the Apple mobile client, including iPhone, iPad and iPod touch where supported by the installed SEB/OS release. The Apple App Store also lists Apple Vision availability; its assessment-mode behavior is not verified here. The app does not reject students by operating system or user-agent string. Verification checks the saved settings, with optional build allowlisting in Strict mode.

- [Official SEB downloads and OS requirements](https://safeexambrowser.org/download_en.html)
- [Official Apple client listing](https://apps.apple.com/us/app/safeexambrowser/id1155002964)

Use current official SEB releases. Different settings have different platform support, shown in the website editor. Installing a client on a device does not establish that every configurable feature works identically there.

The web build targets Safari 12 syntax and ES2018, covering older system WebViews. It avoids requiring `structuredClone`, `crypto.randomUUID` or `String.replaceAll`; generated IDs still use cryptographically secure randomness. CSS includes sRGB, logical-spacing, viewport-height, focus and flex-gap fallbacks. Missing JavaScript key properties allow the server to check native request headers against the actual request URL; present JavaScript proofs are checked against the exam document URL.

Local HTTP uses `seb://`; HTTPS uses `sebs://`. The localhost Compose override binds only to the host computer. Other devices cannot reach this computer through their own `localhost`: testing actual phones/tablets later needs a reachable local hostname/address, a matching `PUBLIC_ORIGIN` and device-trusted TLS. No staging domain is needed for the local automated drill.

The local recovery/TLS drill passed with 200 students and no lost acknowledged answers. Frontend tests, the older-WebKit build target and synthetic native proofs are software checks, not native-device emulation or proof of kiosk enforcement. No official SEB app or Windows/iOS devices are available in this environment; Safari UI automation expired before producing evidence. Native launch, file import, per-platform settings, recovery and exit remain an explicit acceptance checklist in [VALIDATION.md](VALIDATION.md).
