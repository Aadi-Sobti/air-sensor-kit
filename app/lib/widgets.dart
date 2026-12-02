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

/// The status text with a colored dot: green = working, amber = no new reading, grey = offline / not available.
class StatusLine extends StatelessWidget {
  const StatusLine({super.key, required this.lang, required this.view, required this.now, this.small = true});
  final String lang;
  final SensorView view;
  final DateTime now;
  final bool small;

  @override
  Widget build(BuildContext context) {
    final color = switch (view.status) {
      Status.working => const Color(0xFF2E7D32),
      Status.noFreshReading || Status.stale => const Color(0xFFB26A00),
      Status.loading => Colors.black26,
      _ => const Color(0xFF757575),
    };
    final style = small ? Theme.of(context).textTheme.bodySmall : Theme.of(context).textTheme.bodyMedium;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: EdgeInsets.only(top: small ? 4 : 6, right: 6),
          child: Container(
            width: 8,
            height: 8,
            decoration: BoxDecoration(color: color, shape: BoxShape.circle),
          ),
        ),
        Expanded(child: Text(statusText(lang, view, now), style: style)),
      ],
    );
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
  const Sparkline({super.key, required this.points, required this.level, this.levelLabel = '', this.height = 160});
  final List<ChartPoint> points;
  final double level;
  final String levelLabel;
  final double height;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Semantics(
      label: _summary(),
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(
          painter: _SparkPainter(
            points,
            level,
            levelLabel,
            t.colorScheme.primary,
            t.colorScheme.onSurfaceVariant,
            t.colorScheme.outlineVariant,
            t.scaffoldBackgroundColor,
          ),
        ),
      ),
    );
  }

  String _summary() {
    final v = points.map((p) => p.$2).whereType<double>();
    if (v.isEmpty) return '';
    final lo = v.reduce((a, b) => a < b ? a : b), hi = v.reduce((a, b) => a > b ? a : b);
    return 'PM2.5 ${lo.toStringAsFixed(1)}–${hi.toStringAsFixed(1)} µg/m³';
  }
}

String hhmm(DateTime t) {
  final l = t.toLocal();
  return '${l.hour.toString().padLeft(2, '0')}:${l.minute.toString().padLeft(2, '0')}';
}

class _SparkPainter extends CustomPainter {
  _SparkPainter(this.points, this.level, this.levelLabel, this.color, this.labelColor, this.gridColor, this.bg);
  final List<ChartPoint> points;
  final double level;
  final String levelLabel;
  final Color color, labelColor, gridColor, bg;

  static const _left = 34.0, _bottom = 18.0, _top = 6.0;

  TextPainter _text(String s, Color c, {FontWeight w = FontWeight.normal}) => TextPainter(
    text: TextSpan(
      text: s,
      style: TextStyle(fontSize: 11, color: c, fontWeight: w),
    ),
    textDirection: TextDirection.ltr,
  )..layout();

  /// A "nice" top for the y axis (1, 2, 2.5, 5 × 10^n) so the labels are round numbers.
  static double niceTop(double v) {
    if (v <= 0) return 1;
    var m = 1.0;
    while (m * 10 <= v) {
      m *= 10;
    }
    while (m > v) {
      m /= 10;
    }
    for (final f in [1.0, 2.0, 2.5, 5.0, 10.0]) {
      if (f * m >= v) return f * m;
    }
    return 10 * m;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final vals = points.map((p) => p.$2).whereType<double>().toList();
    if (vals.isEmpty) return;
    final w = size.width - _left, h = size.height - _bottom - _top;
    final t0 = points.first.$1.millisecondsSinceEpoch.toDouble();
    final t1 = points.last.$1.millisecondsSinceEpoch.toDouble();
    final maxV = niceTop([...vals, level].reduce((a, b) => a > b ? a : b) * 1.1);
    double y(double v) => _top + h - (v / maxV) * h;
    Offset at(DateTime t, double v) =>
        Offset(_left + (t1 == t0 ? w / 2 : (t.millisecondsSinceEpoch - t0) / (t1 - t0) * w), y(v));

    // Grid + y labels (0, half, top).
    final grid = Paint()
      ..color = gridColor
      ..strokeWidth = 1;
    for (final v in [0.0, maxV / 2, maxV]) {
      canvas.drawLine(Offset(_left, y(v)), Offset(size.width, y(v)), grid);
      final tp = _text(v.toStringAsFixed(v % 1 == 0 ? 0 : 1), labelColor);
      tp.paint(canvas, Offset(_left - 6 - tp.width, y(v) - tp.height / 2));
    }
    // x labels: first and last time.
    final a = _text(hhmm(points.first.$1), labelColor), b = _text(hhmm(points.last.$1), labelColor);
    a.paint(canvas, Offset(_left, size.height - a.height));
    b.paint(canvas, Offset(size.width - b.width, size.height - b.height));

    // Level line (dashed) with its label.
    const red = Color(0xFFB00020);
    final ly = y(level);
    final dash = Paint()
      ..color = red
      ..strokeWidth = 1.5;
    for (var x = _left; x < size.width; x += 10) {
      canvas.drawLine(Offset(x, ly), Offset((x + 5).clamp(_left, size.width), ly), dash);
    }

    // The readings: a line (with gaps for missing hours) and a soft fill under it.
    final line = Paint()
      ..color = color
      ..strokeWidth = 2.5
      ..style = PaintingStyle.stroke
      ..strokeJoin = StrokeJoin.round;
    final fill = Paint()..color = color.withValues(alpha: 0.12);
    final dot = Paint()..color = color;
    final segs = <List<Offset>>[];
    var cur = <Offset>[];
    for (final p in points) {
      if (p.$2 == null) {
        if (cur.isNotEmpty) segs.add(cur);
        cur = [];
        continue;
      }
      cur.add(at(p.$1, p.$2!));
    }
    if (cur.isNotEmpty) segs.add(cur);
    final base = y(0);
    for (final seg in segs) {
      if (seg.length == 1) {
        canvas.drawCircle(seg.first, 3, dot);
        continue;
      }
      final path = Path()..moveTo(seg.first.dx, seg.first.dy);
      for (final o in seg.skip(1)) {
        path.lineTo(o.dx, o.dy);
      }
      canvas.drawPath(
        Path.from(path)
          ..lineTo(seg.last.dx, base)
          ..lineTo(seg.first.dx, base)
          ..close(),
        fill,
      );
      canvas.drawPath(path, line);
    }
    // The newest reading as a dot.
    final last = segs.isEmpty ? null : segs.last.last;
    if (last != null) canvas.drawCircle(last, 3.5, dot);

    // The level's label, drawn last on a background so the readings never hide it.
    if (levelLabel.isNotEmpty) {
      final lt = _text('$levelLabel ${level.toStringAsFixed(level % 1 == 0 ? 0 : 1)}', red, w: FontWeight.w600);
      final at = Offset(_left + 4, (ly - lt.height - 2).clamp(0, size.height - _bottom - lt.height));
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromLTWH(at.dx - 3, at.dy - 1, lt.width + 6, lt.height + 2),
          const Radius.circular(4),
        ),
        Paint()..color = bg.withValues(alpha: 0.85),
      );
      lt.paint(canvas, at);
    }
  }

  @override
  bool shouldRepaint(_SparkPainter old) =>
      old.points != points || old.level != level || old.levelLabel != levelLabel || old.color != color;
}

/// Horizontal padding that keeps content in a readable column on wide (desktop / tablet) screens.
EdgeInsets pagePadding(BuildContext context, {double base = 16, double top = 16, double bottom = 16}) {
  const maxWidth = 640.0;
  final w = MediaQuery.sizeOf(context).width;
  final side = w > maxWidth + 2 * base ? (w - maxWidth) / 2 : base;
  return EdgeInsets.fromLTRB(side, top, side, bottom);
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
      TextEditingController(text: widget.initial.isCustom ? _fmt(widget.initial.above) : '');
  static String _fmt(double v) => v.toStringAsFixed(v % 1 == 0 ? 0 : 1);
  String? _err;
  bool _picked = false; // the person tapped a choice (so focus the number field only then, not when a screen opens)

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
    // Only the radio buttons go inside the RadioGroup: anything else in it (the title, the number field, the notes) is
    // merged into the group for screen readers, and the number field's tap area would cover the whole list.
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Semantics(
          container: true,
          header: true,
          child: Text(tr(lang, 'level.title'), style: Theme.of(context).textTheme.titleMedium)),
      RadioGroup<String>(
        groupValue: _key,
        onChanged: (v) {
          setState(() {
            _key = v ?? _key;
            _picked = true;
          });
          _emit();
        },
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          for (final c in kCategories.where((c) => c.above != null))
            RadioListTile<String>(
              value: c.key,
              contentPadding: EdgeInsets.zero,
              secondary: Container(width: 22, height: 22, decoration: BoxDecoration(color: c.color, shape: BoxShape.circle,
                  border: Border.all(color: Colors.black26))),
              title: Text(tr(lang, 'level.category', {'name': tr(lang, 'aqi.${c.key}'), 'value': c.above!.toStringAsFixed(1)})),
            ),
          RadioListTile<String>(value: 'custom', contentPadding: EdgeInsets.zero, title: Text(tr(lang, 'level.custom'))),
        ]),
      ),
      if (_key == 'custom')
        Semantics(
          container: true,
          child: Padding(
            padding: const EdgeInsets.only(left: 16, right: 16, bottom: 8),
            child: TextField(
              key: const Key('customLevel'),
              autofocus: _picked,
              controller: _custom,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
              decoration: InputDecoration(labelText: tr(lang, 'level.customHint'), errorText: _err),
              onChanged: (_) => _emit(),
            ),
          ),
        ),
      Semantics(container: true, child: Text(tr(lang, 'level.note'), style: Theme.of(context).textTheme.bodySmall)),
      if (widget.raw)
        Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Semantics(
              container: true, child: Text(tr(lang, 'level.rawNote'), style: Theme.of(context).textTheme.bodySmall)),
        ),
    ]);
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
