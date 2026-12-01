import 'levels.dart';

/// Where a sensor's readings come from.
/// - prosefire: our server, EPA-corrected PM2.5 + AQI, push alerts.
/// - madavi: any Sensor.Community-style sensor by chip ID, through our server's cached proxy; RAW, not corrected;
///   alerts only inside the app.
enum Source { prosefire, madavi }

/// A ProseFire sensor code as printed on the card (e.g. K7Q2MX), or null.
String? normalizeCode(String input) {
  final c = input.trim().toUpperCase().replaceAll(RegExp(r'[\s-]'), '');
  return RegExp(r'^[A-Z0-9]{4,12}$').hasMatch(c) ? c : null;
}

/// A Sensor.Community / Madavi chip ID ("esp8266-12345678", or just the digits), or null.
String? normalizeChipId(String input) {
  final c = input.trim().toLowerCase().replaceAll(' ', '');
  final m = RegExp(r'^(?:esp8266-)?(\d{1,10})$').firstMatch(c);
  return m == null ? null : 'esp8266-${m.group(1)}';
}

class WatchedSensor {
  const WatchedSensor({required this.source, required this.id, required this.level, this.name});
  final Source source;
  final String id; // ProseFire code, or Madavi chip ID
  final AlertLevel level;
  final String? name;

  String get key => '${source.name}:$id';
  String get label => (name == null || name!.isEmpty) ? id : name!;

  WatchedSensor copyWith({AlertLevel? level, String? name}) =>
      WatchedSensor(source: source, id: id, level: level ?? this.level, name: name ?? this.name);

  Map<String, Object?> toJson() => {'source': source.name, 'id': id, 'level': level.toJson(), 'name': name};
  static WatchedSensor? fromJson(Object? j) {
    if (j is! Map) return null;
    final source = Source.values.where((s) => s.name == j['source']).firstOrNull;
    final id = j['id'];
    if (source == null || id is! String) return null;
    final ok = source == Source.prosefire ? normalizeCode(id) : normalizeChipId(id);
    if (ok == null) return null;
    return WatchedSensor(source: source, id: ok, level: AlertLevel.fromJson(j['level']), name: j['name'] as String?);
  }
}

enum Status { loading, working, noFreshReading, offline, stale, notFound, unavailable }

/// What the app currently knows about one sensor.
class SensorView {
  const SensorView({required this.status, this.pm, this.aqi, this.cat, this.updated});
  final Status status;
  final double? pm; // corrected (ProseFire) or raw (Madavi) PM2.5, µg/m³; only set when fresh
  final int? aqi; // ProseFire only
  final String? cat; // ProseFire only
  final DateTime? updated; // newest reading (or upload, if no reading)

  static const loading = SensorView(status: Status.loading);
  bool get fresh => status == Status.working && pm != null;
}

/// One point of a chart: time + PM2.5 (null = no data that hour).
typedef ChartPoint = (DateTime, double?);
