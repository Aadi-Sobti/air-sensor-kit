import 'levels.dart';

/// In-app alerts (Madavi sensors, and ProseFire sensors while push isn't working). The same rule as the server's
/// stepAlert() in backend/functions/src/alerts.ts: alert once when the reading goes above the level; it clears only
/// after staying at or below the level for [clearAfter]; at most one alert per sensor every [minReAlert].
/// Only fresh readings are passed in (never offline/stale ones).
class AlertState {
  const AlertState({this.above = false, this.belowSince, this.lastAlertAt});
  final bool above;
  final DateTime? belowSince;
  final DateTime? lastAlertAt;

  Map<String, Object?> toJson() => {
        'above': above,
        'belowSince': belowSince?.millisecondsSinceEpoch,
        'lastAlertAt': lastAlertAt?.millisecondsSinceEpoch,
      };
  static AlertState fromJson(Object? j) {
    if (j is! Map) return const AlertState();
    DateTime? t(Object? v) => v is int ? DateTime.fromMillisecondsSinceEpoch(v) : null;
    return AlertState(above: j['above'] == true, belowSince: t(j['belowSince']), lastAlertAt: t(j['lastAlertAt']));
  }
}

const Duration clearAfter = Duration(minutes: 30);
const Duration minReAlert = Duration(hours: 3);

class AlertStep {
  const AlertStep(this.next, this.alert);
  final AlertState next;
  final bool alert;
}

AlertStep stepAlert(AlertState s, double pm, double level, DateTime now) {
  if (isAbove(pm, level)) {
    if (s.above) return AlertStep(AlertState(above: true, lastAlertAt: s.lastAlertAt), false);
    final allowed = s.lastAlertAt == null || now.difference(s.lastAlertAt!) >= minReAlert;
    return allowed ? AlertStep(AlertState(above: true, lastAlertAt: now), true) : AlertStep(s, false);
  }
  if (!s.above) return AlertStep(s, false);
  if (s.belowSince == null) return AlertStep(AlertState(above: true, belowSince: now, lastAlertAt: s.lastAlertAt), false);
  if (now.difference(s.belowSince!) >= clearAfter) return AlertStep(AlertState(lastAlertAt: s.lastAlertAt), false);
  return AlertStep(s, false);
}
