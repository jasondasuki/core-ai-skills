---
name: android-gradle-release
description: Build, test, sign and prepare native Android apps for release with Gradle - build types and flavors, signing configs, AAB vs APK, versionCode and versionName, R8 and mapping files, Play App Signing, and verification before handing to Play Console. Use when working on Android Gradle builds, variants, release signing, size or shrinking problems, or preparing an Android release, including Android modules inside Flutter and React Native apps.
---

# Android Gradle Release

Local build, test and release preparation. Uploading to Google Play is out of scope: prepare the artifact and hand the steps to a person.

## 1. Orient

- Read `settings.gradle(.kts)`, `app/build.gradle(.kts)`, `gradle/libs.versions.toml`, `gradle.properties` and the repo's setup docs or scripts.
- List variants: `./gradlew :app:tasks --all | grep -i assemble`, or `./gradlew :app:printVariants` if defined. State the variant you build (for example `trackingDebug`, `pushRelease`).

## 2. Daily commands

| Goal | Command |
|---|---|
| Unit tests | `./gradlew :app:testDebugUnitTest` (or `test<Variant>UnitTest`) |
| Instrumented tests | `./gradlew :app:connectedDebugAndroidTest` (emulator or device) |
| Lint | `./gradlew :app:lint<Variant>` |
| Install debug | `./gradlew :app:install<Variant>` |
| Release bundle (Play) | `./gradlew :app:bundle<Variant>Release` |
| Release APK (side-load) | `./gradlew :app:assemble<Variant>Release` |
| Signing info | `./gradlew :app:signingReport` |

## 3. Variants and flavors

- Use flavors for modes that change dependencies or manifest content (for example Tracking vs Push). A mode that must not carry push setup should not even include `google-services.json` or the messaging dependency: put them in the flavor's source set and dependency configuration (`pushImplementation`).
- Build types: `debug` (debuggable, no shrinking) and `release` (R8, signing). Keep application IDs per flavor explicit; changing one needs a person's approval.

## 4. Signing

- Read keystore path, alias and passwords from environment variables or an untracked `keystore.properties`; never hardcode or commit them, never print them.
- With Play App Signing, you sign the bundle with the **upload key**; Google holds the app signing key. Losing the upload key is recoverable through Play support, but costs time, so do not rotate it without a person's approval.
- Verify a built artifact: `apksigner verify --print-certs app.apk`; for bundles, inspect with `bundletool` (`bundletool build-apks --bundle=app.aab --output=app.apks`, then install on a device).

## 5. Versioning

- `versionCode` must increase on every upload and never repeat; `versionName` is the user-facing string. Derive both from one place (CI build number, a properties file, or git) and state the values in the release summary.

## 6. Shrinking and symbols

- Release builds with `minifyEnabled true` (R8) produce `mapping.txt`; keep it per version and upload it to Play and the crash tool (Crashlytics, Sentry), or stack traces are unreadable.
- Keep rules for reflection, serialization and SDK classes in `proguard-rules.pro`; when a release-only crash appears, suspect missing keep rules first, and reproduce on the release variant, not debug.
- Native libraries: upload native debug symbols if the project ships NDK code.

## 7. Release-readiness checklist

1. `targetSdk` and `minSdk` match the current Play requirement; confirm against Play's current policy page rather than memory.
2. Permissions in the merged manifest are intentional (`./gradlew :app:process<Variant>Manifest`, inspect the merged file); `POST_NOTIFICATIONS` is declared if the app shows notifications on Android 13+.
3. Release variant installs and passes a smoke test on a real device or emulator, not only debug.
4. Bundle size and 64-bit libraries sane; check Play's current page-size and ABI requirements when native code is involved.
5. Mapping file saved, version values recorded, release notes drafted.
6. Output the artifact path and the hand-off steps for Play Console (track, rollout percentage), and stop.

## Pitfalls

| Symptom | Likely cause |
|---|---|
| Upload rejected: version code already used | `versionCode` not bumped |
| Release crashes, debug fine | Missing R8 keep rules |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | Installed copy signed with a different key; uninstall |
| Push flavor builds fail with missing `google-services.json` | File absent from the flavor source set |
