---
name: push-notification-setup
description: Set up and debug mobile push notifications end to end - FCM on Android, APNs on iOS, Firebase configuration files, permissions, Android channels, iOS entitlements and sandbox vs production, notification service extensions, and the Flutter, React Native and Expo packages. Use when adding push to an Android or iOS app, when tokens are missing, or when notifications do not arrive, show wrongly or open the wrong screen.
---

# Push Notification Setup

Push crosses four systems: the app, the OS, the push service (FCM or APNs) and your backend or provider. Verify each link in order.

## 1. Orient

- Which push path does the app use: FCM on both platforms, FCM on Android + direct APNs on iOS, or a third-party SDK that wraps them? Read the SDK's own setup docs first and follow them.
- Real device required for iOS push; the iOS simulator cannot receive APNs pushes.

## 2. Android (FCM)

1. Firebase project and Android app registered with the exact application ID (per flavor); download `google-services.json` and keep it out of git.
2. Gradle: Google services plugin and Firebase Messaging dependency, only in the variants that use push.
3. Android 13+ (API 33): declare `POST_NOTIFICATIONS` in the manifest and request it at runtime.
4. Create a notification channel before showing notifications (API 26+).
5. A `FirebaseMessagingService` (or the SDK's equivalent) handles token refresh and incoming messages.
6. Notification messages are shown by the system when the app is in the background; data-only messages always reach your code. Choose by whether the app must process the payload.

## 3. iOS (APNs)

1. Apple Developer: App ID with Push Notifications enabled; create an APNs **auth key** (`.p8`, one per team, covers all apps and both environments) or per-app certificates. Record Key ID and Team ID; never commit the key.
2. Xcode: Push Notifications capability (adds `aps-environment`) and, if needed, Background Modes > Remote notifications.
3. Request authorization (`UNUserNotificationCenter`) and call `registerForRemoteNotifications`; read the device token in `didRegisterForRemoteNotificationsWithDeviceToken`.
4. **Sandbox vs production**: builds run from Xcode use the development environment; TestFlight and App Store builds use production. The push provider's configured environment must match, or nothing arrives.
5. If FCM delivers to iOS, upload the APNs key to the Firebase project, and add `GoogleService-Info.plist` (kept out of git).
6. Rich or modified notifications need a Notification Service Extension with its own bundle ID, profile and `mutable-content: 1` in the payload.

## 4. Cross-platform

| Stack | Notes |
|---|---|
| Flutter | `firebase_messaging` (+ `flutter_local_notifications` for foreground display); handle the background handler as a top-level function; `pod install` after changes |
| React Native | Native setup is the same as above; a JS package only bridges it |
| Expo | Needs a development build, not Expo Go; configure through config plugins and `app.config`, then `prebuild --clean`; `expo-notifications` gives an Expo or device push token |

## 5. Deep links and payloads

- Put routing data in the data payload (for example a `deep_link` field) and handle it in tap handlers for both foreground and cold start; test both.
- Keep payloads small and do not put secrets or PII in them.

## 6. Debug order when nothing arrives

1. Permission granted, and notifications not disabled for the app in OS settings?
2. Token obtained and sent to the backend? (Log only a masked prefix.)
3. Right environment: iOS sandbox vs production; correct Firebase project and app ID or bundle ID?
4. Credentials uploaded to the push provider (APNs key in Firebase, or in the vendor dashboard)?
5. Payload valid for the OS (notification vs data message, `mutable-content`, channel ID on Android)?
6. Device state: Do Not Disturb, battery optimization, app force-stopped (Android blocks delivery until relaunch).

## 7. Safety

- Test with a single known device or a test segment. Ask a person before sending to real users.
- Never print or store full device tokens, server keys, service account JSON or `.p8` keys.
- Report push as unverified unless it was received on a real device in the stated build mode.
