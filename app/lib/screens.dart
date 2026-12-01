import 'package:flutter/material.dart';

import 'app_state.dart';
import 'levels.dart';
import 'models.dart';
import 'strings.dart';
import 'widgets.dart';

/// Home: the sensors you watch, with the safety line, push status and any "above your level" alerts.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.c, this.now = DateTime.now});
  final AppController c;
  final DateTime Function() now;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  bool _showing = false;

  @override
  void initState() {
    super.initState();
    widget.c.addListener(_onChange);
    WidgetsBinding.instance.addPostFrameCallback((_) => _onChange());
  }

  @override
  void dispose() {
    widget.c.removeListener(_onChange);
    super.dispose();
  }

  /// Shows in-app alerts (one at a time) and push messages that arrived while the app is open.
  Future<void> _onChange() async {
    if (!mounted) return;
    final c = widget.c;
    while (c.pendingNotes.isNotEmpty) {
      final n = c.pendingNotes.removeAt(0);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('${n.title}\n${n.body}'),
        duration: const Duration(seconds: 12),
      ));
    }
    if (_showing || c.pendingAlerts.isEmpty) return;
    _showing = true;
    final a = c.pendingAlerts.removeAt(0);
    final lang = c.lang;
    final raw = a.sensor.source == Source.madavi;
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(tr(lang, 'alert.title', {'name': a.sensor.label})),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(tr(lang, raw ? 'alert.bodyRaw' : 'alert.body',
              {'value': a.pm.toStringAsFixed(1), 'level': levelText(lang, a.sensor.level)})),
          const SizedBox(height: 12),
          Text(tr(lang, 'safety'), style: const TextStyle(fontWeight: FontWeight.w600)),
        ]),
        actions: [TextButton(onPressed: () => Navigator.of(ctx).pop(), child: Text(tr(lang, 'alert.ok')))],
      ),
    );
    _showing = false;
    _onChange();
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.c;
    final lang = c.lang;
    final now = widget.now();
    final above = c.aboveNow;
    final anyPf = c.sensors.any((s) => s.source == Source.prosefire);
    final anyMadavi = c.sensors.any((s) => s.source == Source.madavi);
    final pushKey = switch (c.pushState) {
      PushState.on => 'push.on',
      PushState.denied => 'push.denied',
      PushState.error => 'push.failed',
      PushState.off => 'push.off',
    };
    return Scaffold(
      appBar: AppBar(
        title: Text(tr(lang, 'app.title')),
        actions: [
          TextButton(onPressed: () => c.setLang(lang == 'es' ? 'en' : 'es'), child: Text(tr(lang, 'home.language'))),
          IconButton(
              tooltip: tr(lang, 'home.refresh'),
              onPressed: c.refreshing ? null : c.refresh,
              icon: const Icon(Icons.refresh)),
          IconButton(
              tooltip: tr(lang, 'home.about'),
              onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => AboutScreen(lang: lang))),
              icon: const Icon(Icons.info_outline)),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => AddSensorScreen(c: c))),
        icon: const Icon(Icons.add),
        label: Text(tr(lang, 'home.add')),
      ),
      body: RefreshIndicator(
        onRefresh: c.refresh,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 96),
          children: [
            SafetyBanner(lang: lang),
            const SizedBox(height: 12),
            if (above.isNotEmpty)
              Card(
                color: const Color(0xFFFFEBEE),
                child: ListTile(
                  leading: const Icon(Icons.notifications_active, color: Color(0xFFB00020)),
                  title: Text(tr(lang, 'home.aboveNow', {'names': above.map((s) => s.label).join(', ')})),
                ),
              ),
            if (c.loadError)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Text(tr(lang, 'home.loadError'), style: const TextStyle(color: Color(0xFFB00020))),
              ),
            if (c.sensors.isEmpty)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 32, horizontal: 8),
                child: Text(tr(lang, 'home.empty'), style: Theme.of(context).textTheme.titleMedium, textAlign: TextAlign.center),
              ),
            for (final s in c.sensors) _SensorCard(c: c, s: s, now: now),
            const SizedBox(height: 12),
            if (anyPf) Text(tr(lang, pushKey), style: Theme.of(context).textTheme.bodyMedium),
            if (anyMadavi) Text(tr(lang, 'delivery.madavi'), style: Theme.of(context).textTheme.bodyMedium),
            const SizedBox(height: 4),
            Text(tr(lang, 'home.refreshNote'), style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

class _SensorCard extends StatelessWidget {
  const _SensorCard({required this.c, required this.s, required this.now});
  final AppController c;
  final WatchedSensor s;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final lang = c.lang;
    final v = c.viewOf(s);
    final raw = s.source == Source.madavi;
    final isAboveNow = v.fresh && isAbove(v.pm!, s.level.above);
    return Card(
      child: InkWell(
        onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => SensorScreen(c: c, sensorKey: s.key))),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            ReadingBox(lang: lang, sensor: s, view: v),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(s.label, style: Theme.of(context).textTheme.titleMedium),
                if (s.label != s.id) Text(s.id, style: Theme.of(context).textTheme.bodySmall),
                const SizedBox(height: 4),
                SourceBadge(lang: lang, source: s.source),
                const SizedBox(height: 4),
                if (v.fresh) Text(tr(lang, raw ? 'reading.pmRaw' : 'reading.pm', {'value': v.pm!.toStringAsFixed(1)})),
                if (v.fresh && !raw && v.cat != null) Text(tr(lang, 'aqi.${v.cat}')),
                Text(statusText(lang, v, now), style: Theme.of(context).textTheme.bodySmall),
                Text(tr(lang, 'level.current', {'level': levelText(lang, s.level)}), style: Theme.of(context).textTheme.bodySmall),
                if (isAboveNow)
                  Text(tr(lang, 'reading.aboveLevel'),
                      style: const TextStyle(color: Color(0xFFB00020), fontWeight: FontWeight.bold)),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

/// Add a sensor: a ProseFire code (corrected, push alerts) or a Madavi chip ID (raw, in-app alerts only).
class AddSensorScreen extends StatefulWidget {
  const AddSensorScreen({super.key, required this.c});
  final AppController c;

  @override
  State<AddSensorScreen> createState() => _AddSensorScreenState();
}

class _AddSensorScreenState extends State<AddSensorScreen> {
  Source _source = Source.prosefire;
  final _id = TextEditingController();
  final _name = TextEditingController();
  AlertLevel? _level = AlertLevel.defaultLevel;
  String? _error;
  bool _busy = false;

  @override
  void dispose() {
    _id.dispose();
    _name.dispose();
    super.dispose();
  }

  Future<void> _add() async {
    if (_level == null) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    final err = await widget.c.addSensor(_source, _id.text, name: _name.text, level: _level!);
    if (!mounted) return;
    if (err == null) {
      Navigator.of(context).pop();
    } else {
      setState(() {
        _busy = false;
        _error = err;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final lang = widget.c.lang;
    final madavi = _source == Source.madavi;
    return Scaffold(
      appBar: AppBar(title: Text(tr(lang, 'add.title'))),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        SafetyBanner(lang: lang),
        const SizedBox(height: 16),
        SegmentedButton<Source>(
          segments: [
            ButtonSegment(value: Source.prosefire, label: Text(tr(lang, 'add.kindProsefire'))),
            ButtonSegment(value: Source.madavi, label: Text(tr(lang, 'add.kindMadavi'))),
          ],
          selected: {_source},
          onSelectionChanged: (s) => setState(() {
            _source = s.first;
            _error = null;
          }),
        ),
        const SizedBox(height: 12),
        TextField(
          key: const Key('sensorId'),
          controller: _id,
          autocorrect: false,
          textCapitalization: madavi ? TextCapitalization.none : TextCapitalization.characters,
          decoration: InputDecoration(labelText: tr(lang, madavi ? 'add.chipLabel' : 'add.codeLabel')),
        ),
        if (madavi)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text('${tr(lang, 'add.madaviNote')} ${tr(lang, 'delivery.madavi')}'),
          ),
        const SizedBox(height: 12),
        TextField(controller: _name, maxLength: 40, decoration: InputDecoration(labelText: tr(lang, 'add.nameLabel'))),
        const SizedBox(height: 8),
        LevelPicker(
            key: ValueKey(_source), lang: lang, initial: _level ?? AlertLevel.defaultLevel, raw: madavi,
            onChanged: (l) => setState(() => _level = l)),
        const SizedBox(height: 12),
        if (_error != null) Text(tr(lang, _error!), style: const TextStyle(color: Color(0xFFB00020))),
        const SizedBox(height: 8),
        FilledButton(
          key: const Key('addButton'),
          onPressed: _busy || _level == null ? null : _add,
          child: _busy ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2)) : Text(tr(lang, 'add.button')),
        ),
      ]),
    );
  }
}

/// One sensor: current reading, chart, alert level, how alerts reach you, remove.
class SensorScreen extends StatefulWidget {
  const SensorScreen({super.key, required this.c, required this.sensorKey});
  final AppController c;
  final String sensorKey;

  @override
  State<SensorScreen> createState() => _SensorScreenState();
}

class _SensorScreenState extends State<SensorScreen> {
  Future<List<ChartPoint>>? _chart;
  AlertLevel? _level;

  @override
  void initState() {
    super.initState();
    final s = widget.c.byKey(widget.sensorKey);
    if (s != null) {
      _chart = widget.c.chart(s);
      _level = s.level;
    }
  }

  Future<void> _remove(WatchedSensor s) async {
    final lang = widget.c.lang;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        content: Text(tr(lang, 'detail.removeConfirm', {'name': s.label})),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(tr(lang, 'detail.cancel'))),
          TextButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text(tr(lang, 'detail.removeYes'))),
        ],
      ),
    );
    if (ok == true) {
      await widget.c.remove(s.key);
      if (mounted) Navigator.of(context).pop();
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.c,
      builder: (context, _) {
        final c = widget.c;
        final lang = c.lang;
        final s = c.byKey(widget.sensorKey);
        if (s == null) return const Scaffold();
        final v = c.viewOf(s);
        final raw = s.source == Source.madavi;
        final now = DateTime.now();
        return Scaffold(
          appBar: AppBar(title: Text(s.label)),
          body: ListView(padding: const EdgeInsets.all(16), children: [
            SafetyBanner(lang: lang),
            const SizedBox(height: 16),
            Row(children: [
              ReadingBox(lang: lang, sensor: s, view: v, size: 90),
              const SizedBox(width: 16),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  SourceBadge(lang: lang, source: s.source),
                  const SizedBox(height: 6),
                  if (v.fresh) Text(tr(lang, raw ? 'reading.pmRaw' : 'reading.pm', {'value': v.pm!.toStringAsFixed(1)})),
                  if (v.fresh && !raw && v.cat != null) Text(tr(lang, 'aqi.${v.cat}')),
                  Text(statusText(lang, v, now)),
                ]),
              ),
            ]),
            const SizedBox(height: 16),
            Text(tr(lang, raw ? 'detail.chartRaw' : 'detail.chart24'), style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 8),
            FutureBuilder<List<ChartPoint>>(
              future: _chart,
              builder: (context, snap) {
                final pts = snap.data ?? const [];
                if (snap.connectionState != ConnectionState.done) return const LinearProgressIndicator();
                if (pts.every((p) => p.$2 == null)) return Text(tr(lang, 'detail.noChart'));
                return Sparkline(points: pts, level: s.level.above);
              },
            ),
            const SizedBox(height: 16),
            LevelPicker(lang: lang, initial: s.level, raw: raw, onChanged: (l) => setState(() => _level = l)),
            Align(
              alignment: Alignment.centerLeft,
              child: FilledButton(
                onPressed: _level == null || _level == s.level
                    ? null
                    : () async {
                        await c.update(s.key, level: _level);
                        if (context.mounted) {
                          ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(tr(lang, 'detail.saved'))));
                        }
                      },
                child: Text(tr(lang, 'detail.save')),
              ),
            ),
            const SizedBox(height: 12),
            Text(tr(lang, raw ? 'delivery.madavi' : c.pushActiveFor(s) ? 'delivery.push' : 'delivery.inApp')),
            if (raw) Padding(padding: const EdgeInsets.only(top: 8), child: Text(tr(lang, 'add.madaviNote'))),
            const SizedBox(height: 24),
            OutlinedButton.icon(
              onPressed: () => _remove(s),
              icon: const Icon(Icons.delete_outline),
              label: Text(tr(lang, 'detail.remove')),
            ),
          ]),
        );
      },
    );
  }
}

class AboutScreen extends StatelessWidget {
  const AboutScreen({super.key, required this.lang});
  final String lang;

  @override
  Widget build(BuildContext context) {
    final h = Theme.of(context).textTheme.titleMedium;
    return Scaffold(
      appBar: AppBar(title: Text(tr(lang, 'about.title'))),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        SafetyBanner(lang: lang),
        const SizedBox(height: 16),
        Text(tr(lang, 'about.how'), style: h),
        Text(tr(lang, 'about.howText')),
        const SizedBox(height: 16),
        Text(tr(lang, 'about.data'), style: h),
        Text(tr(lang, 'about.dataText')),
        const SizedBox(height: 16),
        Text(tr(lang, 'about.privacy'), style: h),
        Text(tr(lang, 'about.privacyText')),
      ]),
    );
  }
}
