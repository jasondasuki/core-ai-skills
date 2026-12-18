---
name: flutter-build-release
description: Build, test and prepare Flutter apps for Android and iOS release - flutter doctor, flavors and dart-define config, appbundle and ipa builds, versioning in pubspec, obfuscation and symbols, CocoaPods and Gradle interplay, and tests. Use when working on a Flutter app's builds, flavors, signing handoff, release artifacts or "works on Android but not iOS" build problems.
---

# Flutter Build and Release

Local build, test and release preparation for Flutter. Store upload and `flutter pub publish` are out of scope: prepare the artifact and hand off.

## 1. Orient

- `flutter --version` and `flutter doctor -v`; compare with `environment` in `pubspec.yaml` and any `.fvmrc` or `.tool-versions`.
- Find flavors: Android `productFlavors` in `android/app/build.gradle(.kts)`; iOS schemes and configurations in `ios/Runner.xcodeproj`. Read the repo's setup docs or scripts and reuse them.

## 2. Commands

| Goal | Command |
|---|---|
| Deps | `flutter pub get` (then `cd ios && pod install` on iOS) |
| Static analysis | `flutter analyze` |
| Unit and widget tests | `flutter test` |
| Integration tests | `flutter test integration_test --flavor <f> -d <device>` |
| Run | `flutter run --flavor <f> --dart-define-from-file=<file>.json -d <device>` |
| Android bundle | `flutter build appbundle --flavor <f> --release` |
| Android APK | `flutter build apk --flavor <f> --release` |
| iOS archive/IPA | `flutter build ipa --flavor <f> --release --export-method <app-store\|ad-hoc\|development>` |

When flavors exist, **always pass `--flavor`**; without it Android fails and iOS has no matching scheme.

## 3. Configuration and secrets

- Use `--dart-define` or `--dart-define-from-file` for per-environment values. They are compiled into the app, so they are not secret; keep real secrets server-side.
- Keep generated define files (for example `*.generated.json`) and keystores out of git.
- A mode that must not include a feature (for example push) should be a flavor that excludes its plugin config and native files, not a runtime `if`.

## 4. Versioning

- `version: 1.2.3+45` in `pubspec.yaml`: `1.2.3` is the version name, `45` the build number (Android `versionCode`, iOS `CFBundleVersion`). Override per build with `--build-name` and `--build-number`.

## 5. Signing handoff

- Android: release signing config reads the keystore from env or an untracked properties file; see `android-gradle-release`.
- iOS: scheme, team, profiles and entitlements; see `xcode-build-signing`.

## 6. Obfuscation and symbols

- `--obfuscate --split-debug-info=build/symbols/<version>` shrinks and hides Dart names. Keep the symbols directory per release and upload it to the crash tool, or traces are unreadable.

## 7. Release-readiness checklist

1. `flutter analyze` and `flutter test` pass; integration tests ran on an emulator or device for the changed flows.
2. Release build (not only debug) installs and smoke-tests on a real device.
3. Versions, flavor, `--dart-define` file name and symbols path recorded.
4. After any plugin or Flutter upgrade: `flutter clean`, `flutter pub get`, `pod install`, rebuild both platforms.
5. Output artifact paths and the store hand-off for a person.

## Pitfalls

| Symptom | Likely cause |
|---|---|
| iOS build fails after dependency change | `pod install` skipped; open `Runner.xcworkspace` |
| "No flavor" Gradle or scheme error | Missing `--flavor` |
| Release-only crash | Obfuscation or R8 rules; reproduce in release mode |
| Plugin works on one platform only | Platform-specific setup (permissions, entitlements, `google-services.json`) missing |
