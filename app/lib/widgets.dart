import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'levels.dart';
import 'models.dart';
import 'strings.dart';

/// The safety line. Shown on every main screen (non-negotiable).
class SafetyBanner extends StatelessWidget {
  const SafetyBanner({super.key, required this.lang});
  final String lang;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      container: true,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: const Color(0xFFFFF4E5),
          border: Border.all(color: const Color(0xFFB26A00)),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(children: [
          const Icon(Icons.warning_amber_rounded, color: Color(0xFF8A4B00)),
          const SizedBox(width: 10),
          Expanded(
            child: Text(tr(lang, 'safety'),
                style: const TextStyle(color: Color(0xFF3D2200), fontWeight: FontWeight.w600, fontSize: 15)),
          ),
        ]),
      ),
    );
  }
}

String statusText(String lang, SensorView v, DateTime now) {
  final a = v.updated == null ? null : ago(lang, v.updated!, now);
  switch (v.status) {
    case Status.loading:
      return tr(lang, 'status.loading');
    case Status.working:
      return tr(lang, 'status.working', {'ago': a ?? '—'});
    case Status.noFreshReading:
      return tr(lang, 'status.noFresh');
    case Status.offline:
      return a == null ? tr(lang, 'status.offlineNever') : tr(lang, 'status.offline', {'ago': a});
    case Status.stale:
      return a == null ? tr(lang, 'status.staleUnknown') : tr(lang, 'status.stale', {'ago': a});
    case Status.notFound:
      return tr(lang, 'status.notFound');
    case Status.unavailable:
      return tr(lang, 'status.unavailable');
  }
}

String levelText(String lang, AlertLevel l) => l.isCustom
    ? tr(lang, 'level.customLabel', {'value': l.above.toStringAsFixed(l.above % 1 == 0 ? 0 : 1)})
    : tr(lang, 'level.category', {'name': tr(lang, 'aqi.${l.key}'), 'value': l.above.toStringAsFixed(1)});

/// The big colored reading box. ProseFire: AQI number on its EPA color. Madavi: raw µg/m³ on grey (no AQI, because
/// an AQI from uncorrected readings would be misleading).
class ReadingBox extends StatelessWidget {
  const ReadingBox({super.key, required this.lang, required this.sensor, required this.view, this.size = 64});
  final String lang;
  final WatchedSensor sensor;
  final SensorView view;
  final double size;

  @override
  Widget build(BuildContext context) {
    final raw = sensor.source == Source.madavi;
    final cat = raw ? null : categoryByKey(view.cat);
    final show = view.fresh;
    final bg = show && cat != null ? cat.color : (show && raw ? const Color(0xFFE0E0E0) : kOfflineColor);
    final fg = show && cat != null ? cat.textColor : const Color(0xFF111111);
    final big = !show ? '—' : raw ? view.pm!.toStringAsFixed(1) : '${view.aqi ?? '—'}';
    final small = !show ? '' : raw ? 'µg/m³' : 'AQI';
    return Container(
      width: size * 1.4,
      height: size,
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(10)),
      alignment: Alignment.center,
      padding: const EdgeInsets.all(4),
      // Scales down instead of overflowing with large system font sizes.
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(big, style: TextStyle(color: fg, fontSize: size * 0.38, fontWeight: FontWeight.bold)),
          if (small.isNotEmpty) Text(small, style: TextStyle(color: fg, fontSize: size * 0.16)),
        ]),
      ),
    );
  }
}

/// A small line chart with the alert level drawn as a dashed line. No chart package needed.
class Sparkline extends StatelessWidget {
  const Sparkline({super.key, required this.points, required this.level, this.height = 140});
  final List<ChartPoint> points;
  final double level;
  final double height;

  @override
  Widget build(BuildContext context) => SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(painter: _SparkPainter(points, level, Theme.of(context).colorScheme.primary)),
      );
}

class _SparkPainter extends CustomPainter {
  _SparkPainter(this.points, this.level, this.color);
  final List<ChartPoint> points;
  final double level;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final vals = points.map((p) => p.$2).whereType<double>().toList();
    if (vals.isEmpty) return;
    final t0 = points.first.$1.millisecondsSinceEpoch.toDouble();
    final t1 = points.last.$1.millisecondsSinceEpoch.toDouble();
    final maxV = [...vals, level].reduce((a, b) => a > b ? a : b) * 1.15;
    Offset at(DateTime t, double v) => Offset(
        t1 == t0 ? size.width / 2 : (t.millisecondsSinceEpoch - t0) / (t1 - t0) * size.width,
        size.height - (v / maxV) * size.height);
    // level line
    final ly = size.height - (level / maxV) * size.height;
    final dash = Paint()
      ..color = const Color(0xFFB00020)
      ..strokeWidth = 1.5;
    for (var x = 0.0; x < size.width; x += 10) {
      canvas.drawLine(Offset(x, ly), Offset(x + 5, ly), dash);
    }
    final line = Paint()
      ..color = color
      ..strokeWidth = 2.5
      ..style = PaintingStyle.stroke;
    Path? path;
    for (final p in points) {
      if (p.$2 == null) {
        if (path != null) canvas.drawPath(path, line);
        path = null; // gap for missing hours
        continue;
      }
      final o = at(p.$1, p.$2!);
      if (path == null) {
        path = Path()..moveTo(o.dx, o.dy);
        canvas.drawCircle(o, 2, line);
      } else {
        path.lineTo(o.dx, o.dy);
      }
    }
    if (path != null) canvas.drawPath(path, line);
  }

  @override
  bool shouldRepaint(_SparkPainter old) => old.points != points || old.level != level;
}

/// Pick an EPA AQI category level or a custom µg/m³ number.
class LevelPicker extends StatefulWidget {
  const LevelPicker({super.key, required this.lang, required this.initial, required this.onChanged, this.raw = false});
  final String lang;
  final AlertLevel initial;
  final ValueChanged<AlertLevel?> onChanged; // null = custom number not valid yet
  final bool raw;

  @override
  State<LevelPicker> createState() => _LevelPickerState();
}

class _LevelPickerState extends State<LevelPicker> {
  late String _key = widget.initial.key;
  late final TextEditingController _custom =
      TextEditingController(text: widget.initial.isCustom ? widget.initial.above.toString() : '');
  String? _err;

  @override
  void dispose() {
    _custom.dispose();
    super.dispose();
  }

  void _emit() {
    if (_key != 'custom') {
      widget.onChanged(AlertLevel.category(_key));
      return;
    }
    final v = double.tryParse(_custom.text.trim().replaceAll(',', '.'));
    final ok = v != null && v >= kCustomMin && v <= kCustomMax;
    setState(() => _err = ok || _custom.text.isEmpty ? null : tr(widget.lang, 'level.customError'));
    widget.onChanged(ok ? AlertLevel.custom(v) : null);
  }

  @override
  Widget build(BuildContext context) {
    final lang = widget.lang;
    return RadioGroup<String>(
      groupValue: _key,
      onChanged: (v) {
        setState(() => _key = v ?? _key);
        _emit();
      },
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(tr(lang, 'level.title'), style: Theme.of(context).textTheme.titleMedium),
        for (final c in kCategories.where((c) => c.above != null))
          RadioListTile<String>(
            value: c.key,
            contentPadding: EdgeInsets.zero,
            secondary: Container(width: 22, height: 22, decoration: BoxDecoration(color: c.color, shape: BoxShape.circle,
                border: Border.all(color: Colors.black26))),
            title: Text(tr(lang, 'level.category', {'name': tr(lang, 'aqi.${c.key}'), 'value': c.above!.toStringAsFixed(1)})),
          ),
        RadioListTile<String>(value: 'custom', contentPadding: EdgeInsets.zero, title: Text(tr(lang, 'level.custom'))),
        if (_key == 'custom')
          Padding(
            padding: const EdgeInsets.only(left: 16, right: 16, bottom: 8),
            child: TextField(
              key: const Key('customLevel'),
              controller: _custom,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
              decoration: InputDecoration(labelText: tr(lang, 'level.customHint'), errorText: _err),
              onChanged: (_) => _emit(),
            ),
          ),
        Text(tr(lang, 'level.note'), style: Theme.of(context).textTheme.bodySmall),
        if (widget.raw)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(tr(lang, 'level.rawNote'), style: Theme.of(context).textTheme.bodySmall),
          ),
      ]),
    );
  }
}

class SourceBadge extends StatelessWidget {
  const SourceBadge({super.key, required this.lang, required this.source});
  final String lang;
  final Source source;

  @override
  Widget build(BuildContext context) {
    final raw = source == Source.madavi;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: raw ? const Color(0xFFFFF0F0) : const Color(0xFFEAF4FF),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: raw ? const Color(0xFFB00020) : const Color(0xFF1565C0)),
      ),
      child: Text(tr(lang, raw ? 'source.madavi' : 'source.prosefire'),
          style: TextStyle(fontSize: 12, color: raw ? const Color(0xFF8B0000) : const Color(0xFF0D47A1))),
    );
  }
}
