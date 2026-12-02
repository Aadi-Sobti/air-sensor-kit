import 'dart:async';

import 'package:flutter/foundation.dart';

import 'alert_tracker.dart';
import 'api.dart';
import 'config.dart';
import 'levels.dart';
import 'models.dart';
import 'push.dart';
import 'store.dart';

/// An alert the app shows itself (Madavi sensors, or ProseFire sensors while push isn't working).
class InAppAlert {
  const InAppAlert(this.sensor, this.pm);
  final WatchedSensor sensor;
  final double pm;
}

enum PushState { off, on, denied, error }

const int kMaxSensors = 20; // same limit as the server (ALERTS.maxSensorsPerToken)

class AppController extends ChangeNotifier {
  AppController({required this.api, required this.store, required this.push, DateTime Function()? clock, String? systemLang})
      : _clock = clock ?? DateTime.now,
        lang = store.lang() ?? ((systemLang ?? '').startsWith('es') ? 'es' : 'en'),
        sensors = store.sensors(),
        _alertStates = store.alertStates();

  final ApiClient api;
  final Store store;
  final PushService push;
  final DateTime Function() _clock;

  String lang;
  List<WatchedSensor> sensors;
  final Map<String, SensorView> views = {};
  final Map<String, List<ChartPoint>> _madaviPoints = {};
  final Map<String, AlertState> _alertStates;
  PushState pushState = PushState.off;
  final Set<String> pushFailed = {};
  bool loadError = false;
  bool refreshing = false;
  DateTime? lastRefresh; // when the last refresh finished (shown on the home screen)
  final List<InAppAlert> pendingAlerts = []; // the UI shows and removes these
  // Alerts for ProseFire sensors found before this session's first push check, on a device that already has push set
  // up: shown only if push turns out not to cover that sensor (otherwise the person would get the push AND this).
  final List<InAppAlert> _heldAlerts = [];
  bool _pushChecked = false;
  final List<PushNote> pendingNotes = []; // push messages received while the app is open
  Timer? _timer;
  final List<StreamSubscription<Object?>> _subs = [];

  Future<void> start() async {
    _subs.add(push.onTokenRefresh.listen((t) {
      if (t != store.pushToken()) syncPush(); // a new ID: subscribe again
    }));
    _subs.add(push.onForegroundMessage.listen((n) {
      pendingNotes.add(n);
      notifyListeners();
    }));
    await refresh();
    await syncPush();
    _timer = Timer.periodic(kRefreshEvery, (_) async {
      await refresh();
      await syncPush(); // cheap: only re-sends subscriptions older than kResyncEvery
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    for (final s in _subs) {
      s.cancel();
    }
    super.dispose();
  }

  WatchedSensor? byKey(String key) => sensors.where((s) => s.key == key).firstOrNull;
  SensorView viewOf(WatchedSensor s) => views[s.key] ?? SensorView.loading;

  /// Push alerts reach this sensor even when the app is closed.
  bool pushActiveFor(WatchedSensor s) =>
      s.source == Source.prosefire && pushState == PushState.on && !pushFailed.contains(s.key);

  /// Sensors whose fresh reading is above their level right now.
  List<WatchedSensor> get aboveNow => sensors.where((s) {
        final v = viewOf(s);
        return v.fresh && isAbove(v.pm!, s.level.above);
      }).toList();

  Future<void> setLang(String l) async {
    lang = l;
    await store.saveLang(l);
    notifyListeners();
    await syncPush(); // the server sends alerts in the chosen language
  }

  Future<void> refresh() async {
    if (refreshing) return;
    refreshing = true;
    notifyListeners();
    final now = _clock();
    var error = false;
    try {
      final pf = sensors.where((s) => s.source == Source.prosefire).toList();
      if (pf.isNotEmpty) {
        try {
          final snap = await api.snapshot();
          for (final s in pf) {
            views[s.key] = snap[s.id]?.toView() ?? const SensorView(status: Status.notFound);
          }
        } on ApiException {
          error = true;
          for (final s in pf) {
            views[s.key] = const SensorView(status: Status.unavailable); // never keep an old value as if it were current
          }
        }
      }
      await Future.wait(sensors.where((s) => s.source == Source.madavi).map((s) async {
        try {
          final d = await api.madavi(s.id);
          views[s.key] = d.toView(now);
          _madaviPoints[s.key] = d.points;
        } on ApiException catch (e) {
          if (e.code == 'no_recent_data') {
            views[s.key] = const SensorView(status: Status.stale);
          } else {
            error = true;
            views[s.key] = const SensorView(status: Status.unavailable);
          }
        }
      }));
      _checkAlerts(now);
      loadError = error;
      if (sensors.isNotEmpty) lastRefresh = _clock();
    } finally {
      refreshing = false;
      notifyListeners();
    }
  }

  /// In-app alert check: only fresh readings; the same hysteresis + re-alert interval as the server.
  void _checkAlerts(DateTime now) {
    for (final s in sensors) {
      final v = viewOf(s);
      if (!v.fresh) continue; // offline / stale / no data: never alert
      final step = stepAlert(_alertStates[s.key] ?? const AlertState(), v.pm!, s.level.above, now);
      _alertStates[s.key] = step.next;
      if (!step.alert || pushActiveFor(s)) continue;
      final pushMayCover = !_pushChecked && s.source == Source.prosefire && push.available && store.pushToken() != null;
      (pushMayCover ? _heldAlerts : pendingAlerts).add(InAppAlert(s, v.pm!));
    }
    _alertStates.removeWhere((k, _) => byKey(k) == null);
    store.saveAlertStates(_alertStates);
  }

  /// Adds a sensor after checking it exists. Returns a strings.dart error key, or null when added.
  Future<String?> addSensor(Source source, String rawId, {String? name, AlertLevel level = AlertLevel.defaultLevel}) async {
    final id = source == Source.prosefire ? normalizeCode(rawId) : normalizeChipId(rawId);
    if (id == null) return source == Source.prosefire ? 'add.badCode' : 'add.badChip';
    final w = WatchedSensor(source: source, id: id, level: level, name: name?.trim().isEmpty ?? true ? null : name!.trim());
    if (byKey(w.key) != null) return 'add.already';
    if (sensors.length >= kMaxSensors) return 'add.tooMany';
    try {
      if (source == Source.prosefire) {
        final snap = await api.snapshot();
        final s = snap[id];
        if (s == null) return 'add.notFound';
        views[w.key] = s.toView();
      } else {
        final d = await api.madavi(id);
        views[w.key] = d.toView(_clock());
        _madaviPoints[w.key] = d.points;
      }
    } on ApiException catch (e) {
      if (e.code == 'no_recent_data') return 'add.noData';
      if (e.code == 'bad_chip_id') return 'add.badChip';
      if (e.code == 'not_found') return 'add.notFound';
      return 'add.network';
    }
    sensors = [...sensors, w];
    await store.saveSensors(sensors);
    _checkAlerts(_clock());
    notifyListeners();
    await syncPush();
    return null;
  }

  Future<void> update(String key, {AlertLevel? level, String? name}) async {
    final i = sensors.indexWhere((s) => s.key == key);
    if (i < 0) return;
    final next = [...sensors];
    next[i] = sensors[i].copyWith(level: level, name: name);
    sensors = next;
    if (level != null) {
      _alertStates.remove(key); // a new level starts "clear" (like the server)
      _checkAlerts(_clock()); // ...and is checked against the current reading right away, not 5 min later
    }
    await store.saveSensors(sensors);
    notifyListeners();
    if (level != null) await syncPush();
  }

  Future<void> remove(String key) async {
    final s = byKey(key);
    if (s == null) return;
    sensors = sensors.where((x) => x.key != key).toList();
    views.remove(key);
    _madaviPoints.remove(key);
    _alertStates.remove(key);
    await store.saveSensors(sensors);
    await store.saveAlertStates(_alertStates);
    final sync = store.pushSync()..remove(key);
    await store.savePushSync(sync);
    notifyListeners();
    final token = store.pushToken();
    if (s.source == Source.prosefire && token != null) {
      try {
        await api.unsubscribe(token: token, code: s.id);
      } on ApiException {
        // The server deletes unused subscriptions after 60 days anyway.
      }
    }
  }

  /// Makes sure every ProseFire sensor has a push subscription on the server (re-sent at least daily).
  bool _syncing = false;
  bool _syncAgain = false;

  Future<void> syncPush() async {
    if (_syncing) {
      _syncAgain = true;
      return;
    }
    _syncing = true;
    try {
      await _syncPush();
    } finally {
      _syncing = false;
      _releaseHeldAlerts();
    }
    if (_syncAgain) {
      _syncAgain = false;
      await syncPush();
    }
  }

  void _releaseHeldAlerts() {
    _pushChecked = true;
    if (_heldAlerts.isEmpty) return;
    for (final a in _heldAlerts) {
      final s = byKey(a.sensor.key);
      if (s != null && !pushActiveFor(s)) pendingAlerts.add(InAppAlert(s, a.pm));
    }
    _heldAlerts.clear();
    notifyListeners();
  }

  Future<void> _syncPush() async {
    final pf = sensors.where((s) => s.source == Source.prosefire).toList();
    if (!push.available) {
      pushState = PushState.off;
      notifyListeners();
      return;
    }
    if (pf.isEmpty) return; // don't ask for notification permission before there's anything to alert about
    final perm = await push.requestPermission();
    if (perm != PushPermission.granted) {
      pushState = perm == PushPermission.denied ? PushState.denied : PushState.off;
      notifyListeners();
      return;
    }
    final token = await push.token();
    if (token == null) {
      pushState = PushState.error;
      notifyListeners();
      return;
    }
    final now = _clock();
    final sync = store.pushSync();
    if (store.pushToken() != token) {
      sync.clear(); // new token: subscribe everything again
      await store.savePushToken(token);
    }
    for (final s in pf) {
      final marker = '$lang|${s.level.key}|${s.level.above}';
      final last = sync[s.key];
      final at = int.tryParse(last?.split('|').last ?? '');
      final fresh = last != null && last.startsWith('$marker|') && at != null &&
          now.difference(DateTime.fromMillisecondsSinceEpoch(at)) < kResyncEvery;
      if (fresh && !pushFailed.contains(s.key)) continue;
      try {
        await api.subscribe(token: token, code: s.id, level: s.level, lang: lang);
        sync[s.key] = '$marker|${now.millisecondsSinceEpoch}';
        pushFailed.remove(s.key);
      } on ApiException {
        pushFailed.add(s.key); // in-app alerts cover it until the next try
      }
    }
    sync.removeWhere((k, _) => byKey(k) == null);
    await store.savePushSync(sync);
    pushState = PushState.on;
    notifyListeners();
  }

  /// Chart points: hourly corrected values for the last 24 h (ProseFire), or the last 3 h of raw readings (Madavi).
  Future<List<ChartPoint>> chart(WatchedSensor s) async {
    if (s.source == Source.madavi) return _madaviPoints[s.key] ?? const [];
    final h = await api.history(s.id);
    final from = _clock().subtract(const Duration(hours: 24));
    return h.where((p) => p.$1.isAfter(from)).toList();
  }
}
