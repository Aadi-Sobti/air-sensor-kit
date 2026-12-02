import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:prosefire_alerts/api.dart';
import 'package:prosefire_alerts/app_state.dart';
import 'package:prosefire_alerts/levels.dart';
import 'package:prosefire_alerts/main.dart';
import 'package:prosefire_alerts/models.dart';
import 'package:prosefire_alerts/push.dart';
import 'package:prosefire_alerts/screens.dart';
import 'package:prosefire_alerts/store.dart';
import 'package:prosefire_alerts/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// A fake ProseFire server (never the network, never the real Madavi).
class FakeServer {
  final DateTime now = DateTime.now();
  Map<String, Object?> snap = {};
  Map<String, (int, Object)> madavi = {};
  final List<(String, Map<String, dynamic>)> alertCalls = [];
  bool down = false;

  int get _s => now.millisecondsSinceEpoch ~/ 1000;

  /// UTC hour key (YYYYMMDDHH) of [hoursAgo] hours before now, like the server's history.
  String hourKey(int hoursAgo) {
    final t = now.toUtc().subtract(Duration(hours: hoursAgo));
    String two(int v) => v.toString().padLeft(2, '0');
    return '${t.year}${two(t.month)}${two(t.day)}${two(t.hour)}';
  }

  void prosefire(String code, {double? pm, int? aqi, String? cat, bool on = true}) =>
      snap[code] = {'code': code, 'c': null, 'in': 0, 'pm': pm, 'nc': null, 'aqi': aqi, 'cat': cat, 'upd': _s - 60, 'seen': _s - 60, 'on': on ? 1 : 0};
  void madaviReading(String chip, double pm25, {int ageS = 120}) => madavi[chip] = (200, {
        'ok': true, 'source': 'madavi', 'unofficial': true, 'raw': true, 'chipId': chip, 'sensor': 'PMS',
        'latest': {'ts': _s - ageS, 'pm25': pm25, 'pm10': pm25 + 3, 'pm1': null},
        'points': [[_s - ageS - 300, pm25 - 1], [_s - ageS, pm25]],
      });

  http.Client client() => MockClient((req) async {
        if (down) throw const SocketExceptionLike();
        final p = req.url.path;
        if (p == '/api/v1/snapshot.json') {
          return http.Response(jsonEncode({'v': 2, 'generated': _s, 'correction': 'x', 'sensors': snap.values.toList()}), 200);
        }
        final h = RegExp(r'^/api/v1/sensor/([A-Z0-9]+)/history$').firstMatch(p);
        if (h != null) {
          return snap.containsKey(h.group(1))
              ? http.Response(jsonEncode({'ok': true, 'h': [[hourKey(1), 12.5], [hourKey(2), null]]}), 200)
              : http.Response(jsonEncode({'ok': false, 'error': 'not_found'}), 404);
        }
        final m = RegExp(r'^/api/v1/madavi/(.+)$').firstMatch(p);
        if (m != null) {
          final r = madavi[m.group(1)] ?? (404, {'ok': false, 'error': 'no_recent_data'});
          return http.Response(jsonEncode(r.$2), r.$1);
        }
        if (p == '/api/v1/alerts') {
          alertCalls.add((req.method, jsonDecode(req.body) as Map<String, dynamic>));
          return http.Response(jsonEncode({'ok': true}), 200);
        }
        return http.Response('{}', 404);
      });
}

class SocketExceptionLike implements Exception {
  const SocketExceptionLike();
}

class FakePush implements PushService {
  final _reg = StreamController<String>.broadcast();
  PushPermission perm = PushPermission.granted;
  @override
  bool get available => true;
  @override
  Future<PushPermission> requestPermission() async => perm;
  @override
  Future<String?> token() async => 'cR_7_3mXQ2GB7VCU2h6fHz';
  @override
  Stream<String> get onTokenRefresh => _reg.stream;
  @override
  Stream<PushNote> get onForegroundMessage => const Stream.empty();
}

/// Lets the fake server answer (it needs only microtasks and fake time) while spinners keep animating.
Future<void> settleSlowly(WidgetTester tester) async {
  for (var i = 0; i < 20; i++) {
    await tester.pump(const Duration(milliseconds: 100));
  }
  await tester.pumpAndSettle();
}

Future<AppController> controller(FakeServer s, {PushService? push, DateTime Function()? clock}) async {
  SharedPreferences.setMockInitialValues({});
  final store = await Store.open();
  return AppController(
      api: ApiClient(client: s.client(), base: 'https://example.test'),
      store: store,
      push: push ?? PushService.disabled(),
      clock: clock ?? () => s.now,
      systemLang: 'en');
}

void tall(WidgetTester tester) {
  tester.view.physicalSize = const Size(1000, 4000); // the whole list is built (ListView is lazy)
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
}

void main() {
  group('ApiClient', () {
    test('parses snapshot, history (oldest first) and Madavi; maps errors', () async {
      final s = FakeServer()..prosefire('FDK7NA', pm: 12.3, aqi: 57, cat: 'moderate');
      s.madaviReading('esp8266-11001626', 30.5);
      final api = ApiClient(client: s.client(), base: 'https://example.test');
      final snap = await api.snapshot();
      expect(snap['FDK7NA']!.toView().status, Status.working);
      expect(snap['FDK7NA']!.toView().pm, 12.3);
      final h = await api.history('FDK7NA');
      expect(h.first.$1, DateTime.parse('${s.hourKey(2).substring(0, 8)}T${s.hourKey(2).substring(8)}0000Z'));
      expect(h.first.$2, isNull);
      expect(h.last.$2, 12.5);
      final m = await api.madavi('esp8266-11001626');
      expect(m.pm25, 30.5);
      expect(m.points.length, 2);
      expect(m.toView(s.now).fresh, isTrue);
      expect(m.toView(s.now.add(const Duration(hours: 1))).status, Status.stale);
      await expectLater(api.madavi('esp8266-9'), throwsA(isA<ApiException>().having((e) => e.code, 'code', 'no_recent_data')));
      s.down = true;
      await expectLater(api.snapshot(), throwsA(isA<ApiException>().having((e) => e.code, 'code', 'network')));
    });

    test('offline / no fresh reading are never "working"', () {
      expect(SnapSensor.fromJson({'code': 'A1B2', 'on': 0, 'pm': 50})!.toView().status, Status.offline);
      expect(SnapSensor.fromJson({'code': 'A1B2', 'on': 1, 'pm': null})!.toView().status, Status.noFreshReading);
    });
  });

  group('AppController', () {
    test('adds sensors only after checking them; refuses junk and duplicates', () async {
      final s = FakeServer()..prosefire('FDK7NA', pm: 12.3, aqi: 57, cat: 'moderate');
      s.madaviReading('esp8266-11001626', 20);
      final c = await controller(s);
      expect(await c.addSensor(Source.prosefire, 'nope!'), 'add.badCode');
      expect(await c.addSensor(Source.prosefire, 'ZZZZ99'), 'add.notFound');
      expect(await c.addSensor(Source.madavi, 'esp8266-99'), 'add.noData');
      expect(await c.addSensor(Source.madavi, 'abc'), 'add.badChip');
      expect(await c.addSensor(Source.prosefire, 'fdk7na', name: 'Home'), isNull);
      expect(await c.addSensor(Source.prosefire, 'FDK7NA'), 'add.already');
      expect(await c.addSensor(Source.madavi, '11001626'), isNull);
      expect(c.sensors.map((x) => x.key), ['prosefire:FDK7NA', 'madavi:esp8266-11001626']);
      // persisted
      final again = AppController(api: c.api, store: c.store, push: PushService.disabled(), systemLang: 'es');
      expect(again.sensors.length, 2);
      s.down = true;
      expect(await c.addSensor(Source.prosefire, 'ABCD12'), 'add.network');
    });

    test('in-app alerts: once above the level, never on stale readings, with push off', () async {
      final s = FakeServer()..prosefire('FDK7NA', pm: 10, aqi: 42, cat: 'good');
      s.madaviReading('esp8266-1', 10);
      var now = s.now;
      final c = await controller(s, clock: () => now);
      await c.addSensor(Source.prosefire, 'FDK7NA');
      await c.addSensor(Source.madavi, 'esp8266-1', level: AlertLevel.custom(25));
      expect(c.pendingAlerts, isEmpty);
      s.prosefire('FDK7NA', pm: 40, aqi: 112, cat: 'usg');
      s.madaviReading('esp8266-1', 30, ageS: 45 * 60); // stale: no alert
      await c.refresh();
      expect(c.pendingAlerts.map((a) => a.sensor.id), ['FDK7NA']);
      expect(c.viewOf(c.byKey('madavi:esp8266-1')!).status, Status.stale);
      c.pendingAlerts.clear();
      now = now.add(const Duration(minutes: 5));
      await c.refresh();
      expect(c.pendingAlerts, isEmpty); // still above: no repeat
      s.madaviReading('esp8266-1', 30);
      await c.refresh();
      expect(c.pendingAlerts.map((a) => a.sensor.id), ['esp8266-1']);
      expect(c.aboveNow.length, 2);
      s.prosefire('FDK7NA', pm: 40, on: false); // offline: no current value
      await c.refresh();
      expect(c.viewOf(c.byKey('prosefire:FDK7NA')!).fresh, isFalse);
      expect(c.pushState, PushState.off);
    });

    test('push on: subscribes ProseFire sensors (not Madavi), no in-app duplicate, unsubscribes on remove', () async {
      final s = FakeServer()..prosefire('FDK7NA', pm: 10, aqi: 42, cat: 'good');
      s.madaviReading('esp8266-1', 10);
      final c = await controller(s, push: FakePush());
      await c.addSensor(Source.prosefire, 'FDK7NA', level: AlertLevel.category('unhealthy'));
      await c.addSensor(Source.madavi, 'esp8266-1');
      expect(c.pushState, PushState.on);
      expect(s.alertCalls.length, 1);
      expect(s.alertCalls.single.$1, 'POST');
      expect(s.alertCalls.single.$2, {'token': 'cR_7_3mXQ2GB7VCU2h6fHz', 'code': 'FDK7NA', 'level': 'unhealthy', 'lang': 'en'});
      await c.syncPush();
      expect(s.alertCalls.length, 1); // fresh: not re-sent
      await c.update('prosefire:FDK7NA', level: AlertLevel.custom(20));
      expect(s.alertCalls.last.$2['ugm3'], 20.0);
      await c.setLang('es');
      expect(s.alertCalls.last.$2['lang'], 'es');
      s.prosefire('FDK7NA', pm: 40, aqi: 112, cat: 'usg');
      await c.refresh();
      expect(c.pendingAlerts, isEmpty); // the server sends the push
      await c.remove('prosefire:FDK7NA');
      expect(s.alertCalls.last.$1, 'DELETE');
      expect(s.alertCalls.last.$2, {'token': 'cR_7_3mXQ2GB7VCU2h6fHz', 'code': 'FDK7NA'});
    });

    test('next launch with push on: no in-app duplicate of the push, even before push is checked again', () async {
      final s = FakeServer()..prosefire('FDK7NA', pm: 10, aqi: 42, cat: 'good');
      final push = FakePush();
      final c1 = await controller(s, push: push);
      await c1.addSensor(Source.prosefire, 'FDK7NA'); // subscribed; the push ID is kept on the device
      c1.dispose();
      s.prosefire('FDK7NA', pm: 40, aqi: 112, cat: 'usg'); // goes above while the app is closed
      final c2 = AppController(
        api: c1.api,
        store: await Store.open(),
        push: push,
        clock: () => s.now,
        systemLang: 'en',
      );
      await c2.start(); // refreshes first, then checks push
      expect(c2.pushState, PushState.on);
      expect(c2.pendingAlerts, isEmpty); // the server sends the push
      c2.dispose();

      // Notifications turned off in the phone's settings meanwhile: the held alert is shown in the app instead.
      // (First the air stays below the level long enough for the alert to re-arm: seen below at +1 h and +2 h.)
      s.prosefire('FDK7NA', pm: 10, aqi: 42, cat: 'good');
      final c3 = AppController(
        api: c1.api,
        store: await Store.open(),
        push: push,
        clock: () => s.now.add(const Duration(hours: 1)),
        systemLang: 'en',
      );
      await c3.refresh();
      final c3b = AppController(
        api: c1.api,
        store: await Store.open(),
        push: push,
        clock: () => s.now.add(const Duration(hours: 2)),
        systemLang: 'en',
      );
      await c3b.refresh();
      c3b.dispose();
      s.prosefire('FDK7NA', pm: 40, aqi: 112, cat: 'usg');
      push.perm = PushPermission.denied;
      final c4 = AppController(
        api: c1.api,
        store: await Store.open(),
        push: push,
        clock: () => s.now.add(const Duration(hours: 4)),
        systemLang: 'en',
      );
      await c4.start();
      expect(c4.pushState, PushState.denied);
      expect(c4.pendingAlerts.length, 1);
      c3.dispose();
      c4.dispose();
    });

    test('notification permission denied: says so, alerts stay in-app', () async {
      final s = FakeServer()..prosefire('FDK7NA', pm: 40, aqi: 112, cat: 'usg');
      final c = await controller(s, push: FakePush()..perm = PushPermission.denied);
      await c.addSensor(Source.prosefire, 'FDK7NA');
      expect(c.pushState, PushState.denied);
      expect(c.pendingAlerts.length, 1);
      expect(s.alertCalls, isEmpty);
    });
  });

  group('AppController (level changes)', () {
    test('a lower level is checked against the current reading right away', () async {
      final s = FakeServer()..madaviReading('esp8266-1', 20);
      final c = await controller(s);
      await c.addSensor(Source.madavi, 'esp8266-1'); // default level 35.4: no alert
      expect(c.pendingAlerts, isEmpty);
      await c.update('madavi:esp8266-1', level: AlertLevel.custom(10));
      expect(c.pendingAlerts.length, 1);
      expect(c.aboveNow.single.id, 'esp8266-1');
      expect(c.lastRefresh, isNull); // no refresh ran yet
      await c.refresh();
      expect(c.lastRefresh, isNotNull);
      expect(c.pendingAlerts.length, 1); // no duplicate while it stays above
    });
  });

  group('screens', () {
    testWidgets('home shows the safety line, push status, raw label and an in-app alert with the safety line',
        (tester) async {
      tall(tester);
      final s = FakeServer()..prosefire('FDK7NA', pm: 10, aqi: 42, cat: 'good');
      s.madaviReading('esp8266-1', 40);
      late AppController c;
      await tester.runAsync(() async {
        c = await controller(s);
        await c.addSensor(Source.prosefire, 'FDK7NA', name: 'Home');
        await c.addSensor(Source.madavi, 'esp8266-1');
      });
      await tester.pumpWidget(AlertsApp(c: c));
      await tester.pumpAndSettle();
      // In-app alert dialog (Madavi sensor above the default level), with the safety line.
      expect(find.byType(AlertDialog), findsOneWidget);
      expect(find.textContaining('raw, not corrected'), findsWidgets);
      expect(find.descendant(of: find.byType(AlertDialog), matching: find.textContaining('not a smoke alarm')), findsOneWidget);
      await tester.tap(find.text('OK'));
      await tester.pumpAndSettle();
      expect(find.text('This is not a smoke alarm. It does not replace official warnings or evacuation orders.'), findsOneWidget);
      expect(find.text('Home'), findsOneWidget);
      expect(find.text('42'), findsOneWidget); // AQI on the ProseFire card
      expect(find.text('Madavi · raw, not corrected'), findsOneWidget);
      expect(find.textContaining('Push alerts aren\'t set up'), findsOneWidget);
      expect(find.textContaining('Madavi sensors: alerts show only while this app is open'), findsOneWidget);
      // Spanish
      await tester.tap(find.text('Español'));
      await tester.pumpAndSettle();
      expect(find.text('Esto no es una alarma de humo. No reemplaza los avisos oficiales ni las órdenes de evacuación.'),
          findsOneWidget);
      c.dispose();
    });

    testWidgets('add screen and about screen carry the safety line; bad input shows a plain error', (tester) async {
      tall(tester);
      final s = FakeServer();
      late AppController c;
      await tester.runAsync(() async => c = await controller(s));
      await tester.pumpWidget(AlertsApp(c: c));
      await tester.pumpAndSettle();
      expect(find.textContaining('Add a sensor to see its air'), findsOneWidget);
      await tester.tap(find.text('Add a sensor'));
      await tester.pumpAndSettle();
      expect(find.textContaining('not a smoke alarm'), findsOneWidget);
      await tester.enterText(find.byKey(const Key('sensorId')), 'x!');
      await tester.ensureVisible(find.byKey(const Key('addButton')));
      await tester.tap(find.byKey(const Key('addButton')));
      await tester.pumpAndSettle();
      expect(find.textContaining('doesn\'t look like a sensor code'), findsOneWidget);
      await tester.tap(find.text('Chip ID (Madavi)'));
      await tester.pumpAndSettle();
      expect(find.textContaining('unofficial'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tester.tap(find.byIcon(Icons.info_outline));
      await tester.pumpAndSettle();
      expect(find.textContaining('not a smoke alarm'), findsOneWidget);
      expect(find.textContaining('never ask for your location'), findsOneWidget);
      c.dispose();
    });

    testWidgets('sensor screen: chart, change the level, remove', (tester) async {
      tall(tester);
      final s = FakeServer()..prosefire('FDK7NA', pm: 10, aqi: 42, cat: 'good');
      late AppController c;
      await tester.runAsync(() async {
        c = await controller(s);
        await c.addSensor(Source.prosefire, 'FDK7NA');
      });
      await tester.pumpWidget(AlertsApp(c: c));
      await tester.pumpAndSettle();
      await tester.runAsync(() async {
        await tester.tap(find.text('FDK7NA'));
        await Future<void>.delayed(const Duration(milliseconds: 50)); // history request
      });
      await tester.pumpAndSettle();
      expect(find.textContaining('not a smoke alarm'), findsOneWidget);
      expect(find.text('Last 24 hours (hourly, corrected)'), findsOneWidget);
      expect(find.byType(Sparkline), findsOneWidget);
      expect(find.text('Alerts show only while this app is open.'), findsOneWidget);
      await tester.tap(find.text('My own number'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('customLevel')), '20');
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save level'));
      await tester.pumpAndSettle();
      expect(c.sensors.single.level, AlertLevel.custom(20));
      await tester.tap(find.text('Remove this sensor'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Remove'));
      await tester.pumpAndSettle();
      expect(c.sensors, isEmpty);
      expect(find.textContaining('Add a sensor to see its air'), findsOneWidget);
      c.dispose();
    });
    testWidgets('the custom level field is its own accessible field, not merged into the level list', (tester) async {
      final handle = tester.ensureSemantics();
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: ListView(
              children: [
                const TextField(),
                LevelPicker(lang: 'en', initial: AlertLevel.custom(12), onChanged: (_) {}),
              ],
            ),
          ),
        ),
      );
      final fields = <SemanticsData>[];
      void walk(SemanticsNode n) {
        final d = n.getSemanticsData();
        if (d.flagsCollection.isTextField) fields.add(d);
        n.visitChildren((c) {
          walk(c);
          return true;
        });
      }

      walk(tester.renderObject(find.byType(ListView)).owner!.semanticsOwner!.rootSemanticsNode!);
      final custom = fields.singleWhere((d) => d.value == '12'); // "12", not "12.0"
      expect(custom.label, 'µg/m³ (1 to 500)'); // not "Alert me when … | µg/m³ … | Levels use …"
      handle.dispose();
    });

    testWidgets('adding a sensor that is already above the level: the alert stays up and the add screen closes', (
      tester,
    ) async {
      tall(tester);
      final s = FakeServer()..prosefire('FDK7NA', pm: 40, aqi: 112, cat: 'usg');
      late AppController c;
      await tester.runAsync(() async => c = await controller(s));
      await tester.pumpWidget(AlertsApp(c: c));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Add a sensor'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('sensorId')), 'fdk7na');
      expect(find.text('FDK7NA'), findsOneWidget); // upper-cased as typed
      await tester.tap(find.byKey(const Key('addButton')));
      for (var i = 0; i < 20; i++) {
        await tester.pump(const Duration(milliseconds: 100)); // the (fake) server answers; the dialog animates in
      }
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsOneWidget); // not closed by the add screen's pop
      expect(find.byType(AddSensorScreen), findsNothing);
      await tester.tap(find.text('OK'));
      await tester.pumpAndSettle();
      expect(find.byType(HomeScreen), findsOneWidget);
      expect(find.text('Above your level'), findsOneWidget);
      c.dispose();
    });

    testWidgets('sensor screen: rename, and a chart that fails to load offers a retry', (tester) async {
      tall(tester);
      final s = FakeServer()..prosefire('FDK7NA', pm: 10, aqi: 42, cat: 'good');
      late AppController c;
      await tester.runAsync(() async {
        c = await controller(s);
        await c.addSensor(Source.prosefire, 'FDK7NA');
      });
      await tester.pumpWidget(AlertsApp(c: c));
      await tester.pumpAndSettle();
      s.down = true;
      await tester.tap(find.text('FDK7NA'));
      await settleSlowly(tester);
      expect(find.textContaining('Couldn\'t load the chart'), findsOneWidget);
      s.down = false;
      await tester.tap(find.text('Try again'));
      await settleSlowly(tester);
      expect(find.byType(Sparkline), findsOneWidget);
      await tester.tap(find.byIcon(Icons.edit_outlined));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('renameField')), '  Kitchen ');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(c.sensors.single.name, 'Kitchen');
      expect(find.text('Kitchen'), findsOneWidget); // app bar title
      c.dispose();
    });
  });
}
