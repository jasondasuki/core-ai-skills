---
name: fastlane-lanes
description: Design and maintain fastlane lanes for Android and iOS - Fastfile and Appfile structure, test and build lanes, match for iOS signing, App Store Connect API keys, Play service accounts, build number bumping, CI setup, and separating local-safe lanes from upload lanes. Use when adding or fixing fastlane, automating mobile builds and beta distribution, or reviewing a mobile release pipeline.
---

# fastlane Lanes

fastlane automates build, test, signing and distribution. Split lanes by risk so an agent can run the safe ones and a person runs the ones that publish.

## 1. Orient

- Look for `fastlane/Fastfile`, `Appfile`, `Matchfile`, `Gemfile`, and `.github/workflows` or other CI config. Run via `bundle exec fastlane <lane>` so the Gemfile pins versions.

## 2. Lane layout

Group lanes by what they can affect:

| Class | Examples | Who runs it |
|---|---|---|
| Local-safe | `test`, `lint`, `build_debug`, `build_release_local` (no upload) | Agent or developer |
| Distribution | `beta_ios` (TestFlight), `beta_android` (internal track) | A person, or CI with protected credentials |
| Release | `release_ios`, `release_android`, metadata or screenshot upload | A person only |

Name upload lanes plainly and give them guard rails: `ensure_git_status_clean`, `ensure_git_branch`, and a confirmation or CI-only check.

```ruby
platform :ios do
  lane :test do
    run_tests(scheme: "App")
  end
  lane :build_local do
    build_app(scheme: "App", export_method: "ad-hoc", skip_package_ipa: false)
  end
  lane :beta do
    ensure_git_status_clean
    increment_build_number(build_number: ENV.fetch("BUILD_NUMBER"))
    build_app(scheme: "App", export_method: "app-store")
    upload_to_testflight  # upload lane: person or protected CI only
  end
end

platform :android do
  lane :test do
    gradle(task: "testDebugUnitTest")
  end
  lane :bundle do
    gradle(task: "bundle", build_type: "Release")
  end
  lane :beta do
    upload_to_play_store(track: "internal", aab: ENV.fetch("AAB_PATH"))  # upload lane
  end
end
```

## 3. Signing and credentials

- iOS: `match` stores certificates and profiles in an encrypted private repo; use read-only mode (`readonly: true`) on CI and let only a maintainer create or renew them.
- App Store Connect: `app_store_connect_api_key(key_id:, issuer_id:, key_filepath:)` from env; avoid Apple ID passwords and 2FA sessions on CI.
- Play: a service account JSON referenced by `json_key_file` or `json_key_data`, with the minimum Play Console permissions.
- Never commit or print keys, `.p8`, JSON keys or `MATCH_PASSWORD`; pass them as CI secrets and redact output.

## 4. CI

- Call `setup_ci` on CI so fastlane uses a temporary keychain.
- Cache Bundler, Gradle and CocoaPods/SwiftPM; generate build numbers from CI run numbers so versions never repeat.
- Pin Ruby and fastlane versions; run local-safe lanes on every PR and distribution lanes only on protected branches or tags.

## 5. Review checklist

1. Every lane that uploads is clearly named, guarded and documented; none runs from a PR build.
2. Secrets come only from env or CI secrets.
3. Build numbers are monotonic.
4. Local-safe lanes pass locally before you report done; for upload lanes, give the exact command and stop.

## Pitfalls

| Symptom | Likely cause |
|---|---|
| `match` fails on CI | Not read-only, wrong repo access, or profile for a new bundle ID/extension missing |
| Upload fails with "build number already used" | Build number not bumped |
| Works locally, not on CI | No `setup_ci`; keychain prompt hangs |
| Play upload 403 | Service account lacks Play Console permission for the app |
