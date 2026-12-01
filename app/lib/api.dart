import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'config.dart';
import 'levels.dart';
import 'models.dart';

class ApiException implements Exception {
  ApiException(this.code);
  final String code; // server error code (e.g. not_found, no_recent_data, madavi_unavailable) or "network"
  @override
  String toString() => 'ApiException($code)';
}

/// One sensor in the public snapshot (web/src/snapshot.ts). Never has an address or exact location.
class SnapSensor {
  SnapSensor({required this.code, required this.online, this.pm, this.aqi, this.cat, this.upd, this.seen});
  final String code;
  final bool online;
  final double? pm; // EPA-corrected PM2.5 now; null when offline or no fresh reading
  final int? aqi;
  final String? cat;
  final int? upd; // unix s, newest reading
  final int? seen; // unix s, newest upload

  static SnapSensor? fromJson(Object? j) {
    if (j is! Map || j['code'] is! String) return null;
    double? d(Object? v) => v is num ? v.toDouble() : null;
    int? i(Object? v) => v is num ? v.toInt() : null;
    return SnapSensor(code: j['code'] as String, online: j['on'] == 1, pm: d(j['pm']), aqi: i(j['aqi']),
        cat: j['cat'] as String?, upd: i(j['upd']), seen: i(j['seen']));
  }

  SensorView toView() {
    final t = upd ?? seen;
    final updated = t == null ? null : DateTime.fromMillisecondsSinceEpoch(t * 1000);
    if (!online) return SensorView(status: Status.offline, updated: updated);
    if (pm == null) return SensorView(status: Status.noFreshReading, updated: updated);
    return SensorView(status: Status.working, pm: pm, aqi: aqi, cat: cat, updated: updated);
  }
}

/// Madavi raw readings from our proxy (`GET /api/v1/madavi/<chipId>`). Unofficial and NOT corrected.
class MadaviData {
  MadaviData({required this.chipId, required this.pm25, required this.ts, this.pm10, this.points = const []});
  final String chipId;
  final double pm25;
  final DateTime ts;
  final double? pm10;
  final List<ChartPoint> points;

  SensorView toView(DateTime now) => now.difference(ts) > kMadaviStaleAfter
      ? SensorView(status: Status.stale, updated: ts)
      : SensorView(status: Status.working, pm: pm25, updated: ts);
}

class ApiClient {
  ApiClient({http.Client? client, this.base = kApiBase}) : _http = client ?? http.Client();
  final http.Client _http;
  final String base;
  static const _timeout = Duration(seconds: 15);

  Future<Object?> _send(String method, String path, {Map<String, Object?>? body}) async {
    final req = http.Request(method, Uri.parse('$base$path'));
    if (body != null) {
      req.headers['Content-Type'] = 'application/json';
      req.body = jsonEncode(body);
    }
    late http.Response r;
    try {
      r = await http.Response.fromStream(await _http.send(req).timeout(_timeout)).timeout(_timeout);
    } catch (_) {
      throw ApiException('network');
    }
    Object? j;
    try {
      j = jsonDecode(utf8.decode(r.bodyBytes));
    } catch (_) {
      throw ApiException(r.statusCode == 200 ? 'bad_response' : 'http_${r.statusCode}');
    }
    if (r.statusCode != 200) {
      throw ApiException(j is Map && j['error'] is String ? j['error'] as String : 'http_${r.statusCode}');
    }
    return j;
  }

  /// The public snapshot: every ProseFire sensor's current corrected value, by code.
  Future<Map<String, SnapSensor>> snapshot() async {
    final j = await _send('GET', '/api/v1/snapshot.json');
    final out = <String, SnapSensor>{};
    final list = j is Map ? j['sensors'] : null;
    if (list is List) {
      for (final s in list) {
        final x = SnapSensor.fromJson(s);
        if (x != null) out[x.code] = x;
      }
    }
    return out;
  }

  /// Hourly corrected PM2.5 for a ProseFire sensor (newest first from the server; returned oldest first).
  Future<List<ChartPoint>> history(String code) async {
    final j = await _send('GET', '/api/v1/sensor/${Uri.encodeComponent(code)}/history');
    final h = j is Map ? j['h'] : null;
    final out = <ChartPoint>[];
    if (h is List) {
      for (final p in h) {
        if (p is List && p.length == 2 && p[0] is String && (p[0] as String).length == 10) {
          final k = p[0] as String;
          final t = DateTime.utc(int.parse(k.substring(0, 4)), int.parse(k.substring(4, 6)), int.parse(k.substring(6, 8)),
              int.parse(k.substring(8, 10)));
          out.add((t, p[1] is num ? (p[1] as num).toDouble() : null));
        }
      }
    }
    out.sort((a, b) => a.$1.compareTo(b.$1));
    return out;
  }

  Future<MadaviData> madavi(String chipId) async {
    final j = await _send('GET', '/api/v1/madavi/${Uri.encodeComponent(chipId)}');
    final latest = j is Map ? j['latest'] : null;
    if (latest is! Map || latest['pm25'] is! num || latest['ts'] is! num) throw ApiException('bad_response');
    final pts = <ChartPoint>[];
    final raw = (j as Map)['points'];
    if (raw is List) {
      for (final p in raw) {
        if (p is List && p.length == 2 && p[0] is num && p[1] is num) {
          pts.add((DateTime.fromMillisecondsSinceEpoch((p[0] as num).toInt() * 1000), (p[1] as num).toDouble()));
        }
      }
    }
    return MadaviData(
      chipId: chipId,
      pm25: (latest['pm25'] as num).toDouble(),
      pm10: latest['pm10'] is num ? (latest['pm10'] as num).toDouble() : null,
      ts: DateTime.fromMillisecondsSinceEpoch((latest['ts'] as num).toInt() * 1000),
      points: pts,
    );
  }

  /// Push alerts for a ProseFire sensor (server stores the token hashed as the ID, plus the token; no account).
  Future<void> subscribe({required String token, required String code, required AlertLevel level, required String lang}) =>
      _send('POST', '/api/v1/alerts', body: {'token': token, 'code': code, ...level.toApi(), 'lang': lang});

  /// Stop push alerts for one sensor, or every sensor when [code] is null.
  Future<void> unsubscribe({required String token, String? code}) =>
      _send('DELETE', '/api/v1/alerts', body: {'token': token, 'code': ?code});
}
