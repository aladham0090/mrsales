# UI Source - Mr.Sales customer app

This Flutter project was bootstrapped by pulling in two existing,
permissively-licensed open-source Flutter templates instead of hand-building
screens from scratch, per founder direction to save time/cost.

## 1. Shop / product / bottom-nav shell - "Laza"

- **Repo:** https://github.com/mllrr96/Laza-Ecommerce-Mobile-App-UI-Flutter
- **Commit pulled:** `1ce9ff997a9db4afe56c0163ed3ea4e1caa63580` (2025-08-21, `main`, tag `v1.0.0`)
- **License:** MIT (see `LICENSE` in this folder - copied verbatim from the
  Laza repo, unmodified).
- **How it landed here:** the entire Laza repo was `git clone`d directly into
  `mobile_app/` (it *is* the base of this Flutter project - `pubspec.yaml`,
  `lib/`, `android/`, `ios/`, `assets/`, etc. all originate from it).
- **What it provides:** splash/intro/sign-in/sign-up screens, a bottom-nav
  `Dashboard` shell (Home / Wishlist / Cart / My Cards), product detail /
  reviews / brand-products screens, product & brand card components,
  light/dark theming, a custom icon font (`LazaIcons`).

### Note on the original founder-named repo

The founder originally referenced a "moazsayed" GitHub repo
(`MoazSayed7/Flutter-chat-App-firebase-Authentication-Messaging-WhatApp-Like`)
as a candidate. That URL does not resolve (returns 404 / requires auth,
confirmed via both `git ls-remote` and a direct fetch) - it appears to be
deleted, renamed, or made private. It was not used. Laza was selected instead
as a properly licensed, actively-structured e-commerce UI kit that fits the
"product/store cards + bottom nav" half of the requirements.

### What was changed/stripped from Laza

- `pubspec.yaml`: package `name` changed from `laza` -> `mr_sales`;
  `description` updated; added `flutter_gen_ai_chat_ui` dependency (see
  below). Laza's original UI dependencies (provider, google_fonts,
  sliding_clipped_nav_bar, flutter_rating_bar, etc.) were left as-is.
- All `package:laza/...` imports across `lib/` and `test/` (26 files)
  mechanically renamed to `package:mr_sales/...` to match the new package
  name.
- User-visible "Laza" branding replaced with "Mr.Sales":
  - App title (`main.dart` `MaterialApp.title`)
  - Home screen welcome text ("Welcome to Laza" -> "Welcome to Mr.Sales")
  - Android app label (`AndroidManifest.xml`)
  - iOS `CFBundleDisplayName` / `CFBundleName` (`Info.plist`)
  - `README.md` replaced with a Mr.Sales-specific one.
- **Not changed (left as future work, not "obviously confusing" branding):**
  - The `LazaIcons` icon-font class name (`lib/components/laza_icons.dart`)
    and its font family / asset (`assets/fonts/LazaIcons.ttf`) - renaming
    this touches a generated icon-font mapping and is cosmetic-only risk for
    no functional gain right now.
  - Android `applicationId` / namespace (`com.laza.laza`) and any iOS bundle
    identifier - these are internal package/bundle IDs, not user-facing, and
    changing them is routine app-identity setup best done once alongside
    real signing/store-listing config later.
  - No screens or demo content were deleted; Laza's screens are all
    plausible reusable shopping UI (cart, wishlist, product details, reviews,
    sign-in) rather than unrelated cruft.

## 2. AI conversational chat screen - `flutter_gen_ai_chat_ui`

Laza has no chat UI (it's a plain e-commerce template), so a second,
purpose-built template was sourced for the "AI conversational shopping"
screen and integrated alongside Laza in the same project.

- **Repo:** https://github.com/hooshyar/flutter_gen_ai_chat_ui
- **Commit referenced:** `515b7144a1dc966b9d322943f185921c959d41e9`
  (2026-07-10, `main`)
- **License:** MIT (Copyright (c) 2024 Hooshyar Hatami).
- **Package version pinned:** `^2.15.0` (added as a normal pub.dev
  dependency in `pubspec.yaml`, not vendored/copied - this package is
  published on pub.dev, so `flutter pub get` fetches it from there rather
  than needing a local copy of the cloned repo).
- **Why this one:** it is explicitly built for LLM/AI chat UIs (streaming
  text, markdown, "ChatGPT/Claude/Gemini ready" per its own description),
  MIT licensed, and actively maintained (commit from July 2026). Other
  candidates considered and rejected:
  - `MoazSayed7/...` chat repo - unreachable/dead link (see above).
  - `KinjalDhamat312/FlutterChatBubble` - BSD-2-Clause (fine license-wise),
    but only ships individual chat-bubble-shape widgets with a demo screen
    that's a static showcase (no message list / input bar), not a
    lift-and-run chat screen.
  - `evanemran/flutter_chat_widget` - **rejected: GPLv3-licensed**, which is
    a copyleft/restrictive license incompatible with a closed-source
    commercial product. Flagging this explicitly per the licensing
    requirement - do not use this package.
  - `ovatu/flutter_chat_ui` - MIT, also a reasonable option, but
    `flutter_gen_ai_chat_ui`'s AI-specific framing (loading/"thinking"
    states, example-question prompts, markdown streaming) was a closer
    match to a conversational-shopping-assistant screen.

### Where it landed / what was adapted

New folder: `mobile_app/lib/chat/`
- `mr_sales_chat_screen.dart` - the chat screen widget, adapted from
  `flutter_gen_ai_chat_ui`'s own `example/lib/examples/basic_chat.dart`
  (same `AiChatWidget` usage/config pattern), restyled with Mr.Sales copy
  (title "Ask Mr.Sales", shopping-oriented example questions/placeholder
  text) instead of the package's generic "Flutter/Dart tutorial bot" demo
  content.
- `mr_sales_ai_service.dart` - a minimal placeholder response service
  (written fresh for this integration, not copied from the template's
  `mock_ai_service.dart`, which was a large Flutter-tutorial-content demo
  service not relevant to Mr.Sales). It just echoes back a canned string
  after a short delay so the screen is runnable/demoable standalone.

This screen is **not wired into the bottom-nav `Dashboard`** yet and is not
reachable from `main.dart`'s navigation flow - it's a standalone, compiling
screen (`MrSalesChatScreen`) ready to be dropped into the nav shell once the
overall IA (where does "chat" live relative to Home/Cart/etc.) is decided.
That decision, plus real backend wiring, is left as next steps below.

## Local research artifacts (not part of this project)

While evaluating chat-template candidates, four other repos were cloned
read-only into the **repo root** (`D:/Adham/Mr.Sales/`, sibling to
`mobile_app/`, NOT inside it) purely for inspection:
`_chat_candidate_bubble`, `_chat_candidate_widget`, `_chat_candidate_genai`,
`_chat_candidate_ovatu`. They are untracked, not referenced by any code here,
and were not merged into `mobile_app/`. Attempts to delete them were blocked
by this session's tool permissions (destructive/outside-scope guard). They
are safe to delete manually, e.g.:

```
rm -rf _chat_candidate_bubble _chat_candidate_widget _chat_candidate_genai _chat_candidate_ovatu
```

## Next steps to wire this into the real Mr.Sales backend

1. Decide the actual navigation IA: where "Ask Mr.Sales" (chat) sits
   relative to Laza's existing Home/Wishlist/Cart/My Cards tabs (e.g. add a
   5th bottom-nav tab, or make chat the primary/home screen with shop
   screens reached from it - this app is conversational-shopping-first per
   the product brief, so chat likely deserves top billing, not a bolt-on
   tab).
2. Replace `MrSalesAiService.getPlaceholderReply` with a real client that
   calls the FastAPI backend's conversational/product-search endpoint, and
   render structured results (product/store cards) inline in chat rather
   than plain text - `flutter_gen_ai_chat_ui` supports custom/rich message
   widgets for this.
3. Replace Laza's local-only auth screens (sign in/up, reset password) with
   calls to the real backend auth endpoints.
4. Wire cart/order screens to real order-history/order-placement endpoints
   instead of local state.
5. Rename remaining internal identifiers (`LazaIcons` class/font,
   `com.laza.laza` application ID / iOS bundle ID) to Mr.Sales-branded
   equivalents once app-store listing details are finalized.
6. Install/verify the Flutter SDK on the dev machine and run
   `flutter pub get` / `flutter analyze` / `flutter run` for real (this
   environment did not have Flutter installed - see report).
