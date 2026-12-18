---
name: mobile-store-submission
description: Prepare a mobile app for Google Play and App Store submission - store listing, privacy and data-safety declarations, privacy manifest, permissions justification, review notes, test tracks and TestFlight, staged rollout, and common rejection causes. Use when preparing a release for store review, filling data-safety or privacy forms, or investigating a store rejection. Produces a checklist and hand-off; never submits.
---

# Mobile Store Submission

Prepare everything for review, then stop. A person presses submit. Store rules change often: confirm requirements (target API level, screenshot sizes, required declarations) against the current Google Play and Apple documentation instead of relying on memory, and cite the page you checked.

## 1. Inputs to gather

App name and IDs (package name, bundle ID), version name and build/versionCode, what changed, SDKs and permissions in the build, data the app and its SDKs collect, whether the app has accounts, tracking or ads, and the target tracks.

## 2. Google Play

- **Tracks:** internal testing, then closed, open, and production. Use internal for smoke tests; roll production out in stages (a percentage) and watch crash-free rate before widening.
- **App signing:** Play App Signing is on; the AAB is signed with the upload key.
- **Data safety form:** declare every data type the app and each SDK collect or share, and why. Derive it from the SDKs' own disclosures, not guesses.
- **Permissions:** every sensitive permission needs a user-visible reason and a declaration where Play requires one (for example location, notifications, background access).
- **Target API level:** must meet the current Play requirement; check before building.
- **Listing:** title, short and full description, screenshots, icon, feature graphic, content rating questionnaire, privacy policy URL, contact email.

## 3. App Store

- **TestFlight:** internal testers first, then external (external builds go through beta review).
- **Privacy:** App Privacy "nutrition labels" must match actual collection, including third-party SDKs; ship `PrivacyInfo.xcprivacy` and make sure bundled SDKs ship theirs; declare tracking and add the App Tracking Transparency prompt if the app tracks.
- **Export compliance:** set `ITSAppUsesNonExemptEncryption` correctly in Info.plist to avoid a blocked build.
- **Review notes:** provide a working demo account and any steps or hardware needed to reach gated features; mention push or background behaviour that a reviewer cannot trigger.
- **Listing:** screenshots for the required device sizes, description, keywords, support and privacy policy URLs, age rating.
- **Release mode:** manual, automatic or phased release.

## 4. Common rejection causes

| Store | Cause |
|---|---|
| Both | Privacy declarations that do not match SDK behaviour |
| Both | Crash or broken login during review; no demo account |
| Both | Permission requested without clear in-app reason |
| Apple | Missing privacy manifest or required-reason API declaration; incomplete metadata; placeholder content |
| Google | Data safety form mismatch; outdated target API; deceptive or missing policy page |

## 5. Output: submission pack

Produce one document containing:

1. Version, build, tracks and rollout plan (start percentage, widening criteria).
2. Checklist per store with each item marked done, missing or needs-person, and the doc page checked.
3. Data collection table (data type, source SDK or code, purpose, shared or not).
4. Review notes and demo account placeholder (`[DEMO_ACCOUNT]`, never a real credential in the repo).
5. Release notes text per locale.
6. Rollback or halt plan (halt rollout, expedite fix, previous build).
7. The exact manual steps for the person who submits.

Do not submit, upload or press release; do not rotate signing credentials or change the package name or bundle ID.
