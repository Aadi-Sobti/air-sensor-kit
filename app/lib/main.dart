// ProseFire Alerts: alerts when a sensor's PM2.5 goes above a level you choose (founder decision 2026-12-01).
// Not a smoke alarm. No account, no location. See app/README.md.
import 'dart:ui' show PlatformDispatcher;

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import 'api.dart';
import 'app_state.dart';
import 'push.dart';
import 'screens.dart';
import 'store.dart';
import 'strings.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final store = await Store.open();
  final push = await FirebasePush.start(); // disabled (in-app alerts only) until the Firebase config exists
  final c = AppController(api: ApiClient(), store: store, push: push, systemLang: PlatformDispatcher.instance.locale.languageCode);
  runApp(AlertsApp(c: c));
  await c.start();
}

class AlertsApp extends StatelessWidget {
  const AlertsApp({super.key, required this.c});
  final AppController c;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: c,
      builder: (context, _) => MaterialApp(
        // On the web this is the browser tab's title: it says when a sensor is above its level, so a person with the
        // app in a background tab can see it (on the web, alerts only show while the app is open).
        title: c.aboveNow.isEmpty ? tr(c.lang, 'app.title') : '${tr(c.lang, 'tab.above')} · ${tr(c.lang, 'app.title')}',
        scrollBehavior: const _DragAnywhere(),
        debugShowCheckedModeBanner: false,
        locale: Locale(c.lang),
        supportedLocales: const [Locale('en'), Locale('es')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        theme: ThemeData(colorSchemeSeed: const Color(0xFF1565C0), useMaterial3: true),
        home: HomeScreen(c: c),
      ),
    );
  }
}

/// Lets a mouse or trackpad drag the lists too, so "pull down to refresh" also works in a desktop browser.
class _DragAnywhere extends MaterialScrollBehavior {
  const _DragAnywhere();
  @override
  Set<PointerDeviceKind> get dragDevices => PointerDeviceKind.values.toSet();
}
