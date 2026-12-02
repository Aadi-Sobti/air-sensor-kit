import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:prosefire_alerts/alert_tracker.dart';
import 'package:prosefire_alerts/levels.dart';
import 'package:prosefire_alerts/models.dart';
import 'package:prosefire_alerts/strings.dart';

void main() {
  group('levels', () {
    final aqiTs = File('../backend/functions/src/lib/aqi.ts');
    test('same breakpoints as the server (backend/functions/src/lib/aqi.ts)', () {
      final src = aqiTs.readAsStringSync();
      // The C_hi of each BP row: [C_lo, C_hi, I_lo, I_hi]
      final rows = RegExp(r'\[\s*([\d.]+),\s*([\d.]+),\s*\d+,\s*\d+\s*\]').allMatches(src).map((m) => double.parse(m.group(2)!)).toList();
      expect(rows.length, 6);
      final above = kCategories.where((c) => c.above != null).map((c) => c.above).toList();
      expect(above, rows.sublist(0, 5)); // alert "at Moderate" = above Good's top, ...
      expect(above, [9.0, 35.4, 55.4, 125.4, 225.4]);
    }, skip: aqiTs.existsSync() ? false : 'needs the full repo (../backend)');

    test('alert thresholds are the EPA 2024 PM2.5 breakpoints', () {
      final above = kCategories.where((c) => c.above != null).map((c) => c.above).toList();
      expect(above, [9.0, 35.4, 55.4, 125.4, 225.4]);
    });

    test('isAbove truncates like the AQI', () {
      expect(isAbove(35.4, 35.4), isFalse);
      expect(isAbove(35.49, 35.4), isFalse);
      expect(isAbove(35.5, 35.4), isTrue);
      expect(categoryForPm(35.5).key, 'usg');
      expect(categoryForPm(9.0).key, 'good');
      expect(categoryForPm(300).key, 'hazardous');
    });

    test('custom levels are 1..500 and round-trip through JSON', () {
      expect(() => AlertLevel.custom(0), throwsArgumentError);
      expect(() => AlertLevel.custom(501), throwsArgumentError);
      expect(() => AlertLevel.category('good'), throwsArgumentError);
      final c = AlertLevel.custom(25.04);
      expect(c.above, 25.0);
      expect(AlertLevel.fromJson(c.toJson()), c);
      expect(c.toApi(), {'level': 'custom', 'ugm3': 25.0});
      expect(AlertLevel.category('unhealthy').toApi(), {'level': 'unhealthy'});
      expect(AlertLevel.fromJson('junk'), AlertLevel.defaultLevel);
    });
  });

  group('in-app alert tracker (same rule as the server)', () {
    final t0 = DateTime(2026, 12, 1, 12);
    test('alerts once, hysteresis before clearing, minimum re-alert interval', () {
      var s = const AlertState();
      var r = stepAlert(s, 20, 35.4, t0);
      expect(r.alert, isFalse);
      r = stepAlert(s, 40, 35.4, t0);
      expect(r.alert, isTrue);
      s = r.next;
      expect(stepAlert(s, 80, 35.4, t0.add(const Duration(minutes: 5))).alert, isFalse);
      s = stepAlert(s, 10, 35.4, t0.add(const Duration(minutes: 10))).next;
      expect(s.above, isTrue);
      expect(s.belowSince, t0.add(const Duration(minutes: 10)));
      expect(stepAlert(s, 40, 35.4, t0.add(const Duration(minutes: 15))).next.belowSince, isNull); // back above: reset
      s = stepAlert(s, 10, 35.4, t0.add(const Duration(minutes: 10) + clearAfter)).next;
      expect(s.above, isFalse);
      expect(stepAlert(s, 40, 35.4, t0.add(const Duration(hours: 1))).alert, isFalse);
      expect(stepAlert(s, 40, 35.4, t0.add(minReAlert)).alert, isTrue);
    });

    test('state survives JSON', () {
      final s = AlertState(above: true, belowSince: t0, lastAlertAt: t0);
      final back = AlertState.fromJson(s.toJson());
      expect(back.above, isTrue);
      expect(back.belowSince, t0);
      expect(AlertState.fromJson(null).above, isFalse);
    });
  });

  group('sensor IDs', () {
    test('ProseFire codes', () {
      expect(normalizeCode(' fdk7na '), 'FDK7NA');
      expect(normalizeCode('FDK-7NA'), 'FDK7NA');
      expect(normalizeCode('ab'), isNull);
      expect(normalizeCode('bad!code'), isNull);
    });
    test('Madavi chip IDs', () {
      expect(normalizeChipId('esp8266-11001626'), 'esp8266-11001626');
      expect(normalizeChipId(' 11001626 '), 'esp8266-11001626');
      expect(normalizeChipId('ESP8266-42'), 'esp8266-42');
      expect(normalizeChipId("esp8266-1' or 1=1"), isNull);
      expect(normalizeChipId('esp8266-12345678901'), isNull);
    });
    test('watch list JSON drops junk', () {
      final w = WatchedSensor(source: Source.madavi, id: 'esp8266-1', level: AlertLevel.custom(20), name: 'Roof');
      final back = WatchedSensor.fromJson(w.toJson())!;
      expect(back.key, 'madavi:esp8266-1');
      expect(back.level, AlertLevel.custom(20));
      expect(back.label, 'Roof');
      expect(WatchedSensor.fromJson({'source': 'madavi', 'id': 'nope'}), isNull);
      expect(WatchedSensor.fromJson({'source': 'other', 'id': 'ABCD'}), isNull);
    });
  });

  group('strings (English + Spanish)', () {
    test('every key in both languages, with the same placeholders', () {
      final en = kStrings['en']!, es = kStrings['es']!;
      expect(es.keys.toSet(), en.keys.toSet());
      final ph = RegExp(r'\{(\w+)\}');
      for (final k in en.keys) {
        expect(ph.allMatches(es[k]!).map((m) => m.group(1)).toSet(), ph.allMatches(en[k]!).map((m) => m.group(1)).toSet(),
            reason: k);
        expect(es[k]!.trim(), isNotEmpty, reason: k);
      }
    });

    final i18nTs = File('../web/src/i18n.ts');
    test('safety line matches the website word for word', () {
      final web = i18nTs.readAsStringSync();
      expect(web.contains(kStrings['en']!['safety']!), isTrue);
      expect(web.contains(kStrings['es']!['safety']!), isTrue);
    }, skip: i18nTs.existsSync() ? false : 'needs the full repo (../web)');

    test('alerts never call a spike a fire', () {
      for (final lang in ['en', 'es']) {
        for (final k in kStrings[lang]!.keys.where((k) => k.startsWith('alert.') || k.startsWith('reading.'))) {
          expect(kStrings[lang]![k]!.toLowerCase(), isNot(matches(RegExp('fire|fuego|incendio'))), reason: '$lang $k');
        }
      }
    });

    test('tr fills placeholders and falls back', () {
      expect(tr('es', 'ago.min', {'n': 5}), 'hace 5 min');
      expect(tr('xx', 'home.add'), 'Add a sensor');
      expect(tr('en', 'no.such.key'), 'no.such.key');
      final now = DateTime(2026, 12, 1, 12);
      expect(ago('en', now.subtract(const Duration(minutes: 3)), now), '3 min ago');
    });
  });
}
