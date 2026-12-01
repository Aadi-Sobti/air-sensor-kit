/// The ProseFire server (Firebase Hosting). The ONE place the base URL lives.
/// Override at build time: `flutter build web --dart-define=API_BASE=https://<prod-site>`.
const String kApiBase = String.fromEnvironment('API_BASE', defaultValue: 'https://prosefire-dev.web.app');

/// How often the app re-reads sensors while it is open (the server's map updates every 5 minutes).
const Duration kRefreshEvery = Duration(minutes: 5);

/// Re-send each push subscription at least this often, so the server keeps it (it deletes unused ones after 60 days).
const Duration kResyncEvery = Duration(hours: 20);

/// A Madavi reading older than this is "stale": shown, but never used for an alert.
const Duration kMadaviStaleAfter = Duration(minutes: 30);
