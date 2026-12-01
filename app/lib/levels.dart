import 'dart:ui' show Color;

/// EPA AQI categories for PM2.5, with the SAME breakpoints the server uses:
/// backend/functions/src/lib/aqi.ts (BP table and ALERT_CATEGORY_ABOVE), from EPA-403/B-26-003 (May 2026), Table 6
/// (2024 revision): https://document.airnow.gov/technical-assistance-document-for-the-reporting-of-daily-air-quailty.pdf
/// "Alert me at `<category>`" = PM2.5 (truncated to 1 decimal, like the AQI) is ABOVE the top of the category below it.
class AqiCategory {
  const AqiCategory(this.key, this.above, this.color, this.textColor);
  final String key; // server key: good, moderate, usg, unhealthy, very_unhealthy, hazardous
  final double? above; // alert threshold in µg/m³ (null for "good": not an alert level)
  final Color color; // EPA colors (Table 1): Green, Yellow, Orange, Red, Purple, Maroon
  final Color textColor;
}

const Color _dark = Color(0xFF111111);
const Color _light = Color(0xFFFFFFFF);
const List<AqiCategory> kCategories = [
  AqiCategory('good', null, Color(0xFF00E400), _dark),
  AqiCategory('moderate', 9.0, Color(0xFFFFFF00), _dark),
  AqiCategory('usg', 35.4, Color(0xFFFF7E00), _dark),
  AqiCategory('unhealthy', 55.4, Color(0xFFFF0000), _light),
  AqiCategory('very_unhealthy', 125.4, Color(0xFF8F3F97), _light),
  AqiCategory('hazardous', 225.4, Color(0xFF7E0023), _light),
];
const Color kOfflineColor = Color(0xFF9E9E9E);

AqiCategory? categoryByKey(String? key) {
  for (final c in kCategories) {
    if (c.key == key) return c;
  }
  return null;
}

/// The category a PM2.5 value falls in (same truncation as the server's AQI).
AqiCategory categoryForPm(double pm) {
  final t = truncate1(pm);
  var cat = kCategories.first;
  for (final c in kCategories) {
    if (c.above != null && t > c.above!) cat = c;
  }
  return cat;
}

double truncate1(double v) => (v < 0 ? 0 : (v * 10 + 1e-9).floorToDouble()) / 10;

/// True when the PM2.5 is above the alert level (same rule as the server's isAbove()).
bool isAbove(double pm, double above) => truncate1(pm) > above;

const double kCustomMin = 1;
const double kCustomMax = 500;

/// The level a person picked: an AQI category, or their own µg/m³ number.
class AlertLevel {
  const AlertLevel._(this.key, this.above);
  final String key; // a category key (not "good") or "custom"
  final double above;

  static AlertLevel category(String key) {
    final c = categoryByKey(key);
    if (c == null || c.above == null) throw ArgumentError('not an alert level: $key');
    return AlertLevel._(key, c.above!);
  }

  static AlertLevel custom(double ugm3) {
    if (!(ugm3 >= kCustomMin && ugm3 <= kCustomMax)) throw ArgumentError('out of range: $ugm3');
    return AlertLevel._('custom', (ugm3 * 10).roundToDouble() / 10);
  }

  static const AlertLevel defaultLevel = AlertLevel._('usg', 35.4);
  bool get isCustom => key == 'custom';

  Map<String, Object> toJson() => {'key': key, 'above': above};
  static AlertLevel fromJson(Object? j) {
    try {
      final m = j as Map<String, Object?>;
      final key = m['key'] as String;
      return key == 'custom' ? custom((m['above'] as num).toDouble()) : category(key);
    } catch (_) {
      return defaultLevel;
    }
  }

  /// Body fields for POST /api/v1/alerts.
  Map<String, Object> toApi() => isCustom ? {'level': 'custom', 'ugm3': above} : {'level': key};

  @override
  bool operator ==(Object other) => other is AlertLevel && other.key == key && other.above == above;
  @override
  int get hashCode => Object.hash(key, above);
}
