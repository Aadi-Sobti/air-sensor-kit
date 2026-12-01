import 'dart:async';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';

/// Push alerts through Firebase Cloud Messaging (FCM). The app works without them: until the founder registers the
/// apps in the Firebase console and builds with the config (app/README.md), [PushService.disabled] is used and
/// alerts show only inside the app.
///
/// Config comes from build-time values (never committed): `flutter run --dart-define-from-file=firebase.env.json`.
/// No `firebase_options.dart` and no google-services files are needed.
class PushConfig {
  const PushConfig({required this.apiKey, required this.appId, required this.senderId, required this.projectId,
      this.iosBundleId = '', this.vapidKey = ''});
  final String apiKey, appId, senderId, projectId, iosBundleId, vapidKey;

  static const _projectId = String.fromEnvironment('FIREBASE_PROJECT_ID');
  static const _senderId = String.fromEnvironment('FIREBASE_SENDER_ID');
  static const _androidKey = String.fromEnvironment('FIREBASE_ANDROID_API_KEY');
  static const _androidApp = String.fromEnvironment('FIREBASE_ANDROID_APP_ID');
  static const _iosKey = String.fromEnvironment('FIREBASE_IOS_API_KEY');
  static const _iosApp = String.fromEnvironment('FIREBASE_IOS_APP_ID');
  static const _iosBundle = String.fromEnvironment('FIREBASE_IOS_BUNDLE_ID');
  static const _webKey = String.fromEnvironment('FIREBASE_WEB_API_KEY');
  static const _webApp = String.fromEnvironment('FIREBASE_WEB_APP_ID');
  static const _vapid = String.fromEnvironment('FIREBASE_WEB_VAPID_KEY');

  /// The config for this platform, or null when it wasn't provided (push stays off).
  static PushConfig? fromEnvironment() {
    String key, app;
    if (kIsWeb) {
      key = _webKey;
      app = _webApp;
      if (_vapid.isEmpty) return null; // web push needs the VAPID key
    } else if (defaultTargetPlatform == TargetPlatform.android) {
      key = _androidKey;
      app = _androidApp;
    } else if (defaultTargetPlatform == TargetPlatform.iOS) {
      key = _iosKey;
      app = _iosApp;
    } else {
      return null;
    }
    if ([key, app, _senderId, _projectId].any((v) => v.isEmpty)) return null;
    return PushConfig(apiKey: key, appId: app, senderId: _senderId, projectId: _projectId, iosBundleId: _iosBundle,
        vapidKey: _vapid);
  }
}

/// A push message that arrived while the app was open (the phone doesn't show those by itself on Android).
class PushNote {
  const PushNote(this.title, this.body);
  final String title, body;
}

enum PushPermission { granted, denied, unavailable }

abstract class PushService {
  static PushService disabled() => _DisabledPush();

  bool get available;
  Future<PushPermission> requestPermission();
  Future<String?> token();
  Stream<String> get onTokenRefresh;
  Stream<PushNote> get onForegroundMessage;
}

class _DisabledPush implements PushService {
  @override
  bool get available => false;
  @override
  Future<PushPermission> requestPermission() async => PushPermission.unavailable;
  @override
  Future<String?> token() async => null;
  @override
  Stream<String> get onTokenRefresh => const Stream.empty();
  @override
  Stream<PushNote> get onForegroundMessage => const Stream.empty();
}

class FirebasePush implements PushService {
  FirebasePush._(this._cfg);
  final PushConfig _cfg;

  /// Starts Firebase if this build has a config; otherwise (or on any error) returns the disabled service.
  static Future<PushService> start() async {
    final cfg = PushConfig.fromEnvironment();
    if (cfg == null) return PushService.disabled();
    try {
      await Firebase.initializeApp(
          options: FirebaseOptions(apiKey: cfg.apiKey, appId: cfg.appId, messagingSenderId: cfg.senderId,
              projectId: cfg.projectId, iosBundleId: cfg.iosBundleId.isEmpty ? null : cfg.iosBundleId));
      if (!await FirebaseMessaging.instance.isSupported()) return PushService.disabled();
      // iOS: show alerts that arrive while the app is open, like the closed-app ones.
      await FirebaseMessaging.instance.setForegroundNotificationPresentationOptions(alert: true, sound: true);
      return FirebasePush._(cfg);
    } catch (e) {
      debugPrint('push disabled: $e');
      return PushService.disabled();
    }
  }

  @override
  bool get available => true;

  @override
  Future<PushPermission> requestPermission() async {
    try {
      final s = await FirebaseMessaging.instance.requestPermission(alert: true, sound: true, badge: false);
      return s.authorizationStatus == AuthorizationStatus.authorized ||
              s.authorizationStatus == AuthorizationStatus.provisional
          ? PushPermission.granted
          : PushPermission.denied;
    } catch (_) {
      return PushPermission.unavailable;
    }
  }

  /// The ID the server sends alerts to. firebase_messaging 17 replaced getToken() with register() + onRegistered,
  /// which gives a Firebase Installation ID (FID); the server sends to it as `fid` (firebase-admin 14).
  @override
  Future<String?> token() async {
    try {
      final id = FirebaseMessaging.instance.onRegistered.first.timeout(const Duration(seconds: 30));
      await FirebaseMessaging.instance.register(vapidKey: kIsWeb ? _cfg.vapidKey : null);
      return await id;
    } catch (e) {
      debugPrint('no push registration: $e');
      return null;
    }
  }

  @override
  Stream<String> get onTokenRefresh => FirebaseMessaging.instance.onRegistered;

  @override
  Stream<PushNote> get onForegroundMessage => FirebaseMessaging.onMessage
      .where((m) => m.notification != null)
      .map((m) => PushNote(m.notification!.title ?? '', m.notification!.body ?? ''));
}
