import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import 'alert_tracker.dart';
import 'models.dart';

/// Everything the app keeps is on this device only: the sensor list, levels, in-app alert state, language and when
/// each push subscription was last sent. Nothing personal; no location.
class Store {
  Store(this._p);
  final SharedPreferences _p;

  static Future<Store> open() async => Store(await SharedPreferences.getInstance());

  List<WatchedSensor> sensors() {
    try {
      final list = jsonDecode(_p.getString('sensors') ?? '[]') as List;
      return list.map(WatchedSensor.fromJson).whereType<WatchedSensor>().toList();
    } catch (_) {
      return [];
    }
  }

  Future<void> saveSensors(List<WatchedSensor> s) => _p.setString('sensors', jsonEncode(s.map((x) => x.toJson()).toList()));

  Map<String, AlertState> alertStates() {
    try {
      final m = jsonDecode(_p.getString('alertStates') ?? '{}') as Map<String, dynamic>;
      return m.map((k, v) => MapEntry(k, AlertState.fromJson(v)));
    } catch (_) {
      return {};
    }
  }

  Future<void> saveAlertStates(Map<String, AlertState> m) =>
      _p.setString('alertStates', jsonEncode(m.map((k, v) => MapEntry(k, v.toJson()))));

  /// Per sensor key: `<lang>|<level key>|<above>|<ms>` of the last successful push subscription.
  Map<String, String> pushSync() {
    try {
      return (jsonDecode(_p.getString('pushSync') ?? '{}') as Map<String, dynamic>).map((k, v) => MapEntry(k, '$v'));
    } catch (_) {
      return {};
    }
  }

  Future<void> savePushSync(Map<String, String> m) => _p.setString('pushSync', jsonEncode(m));

  /// The push token the subscriptions were made with (a new token means re-subscribing everything). Device-only.
  String? pushToken() => _p.getString('pushToken');
  Future<void> savePushToken(String? t) => t == null ? _p.remove('pushToken') : _p.setString('pushToken', t);

  String? lang() => _p.getString('lang');
  Future<void> saveLang(String l) => _p.setString('lang', l);
}
