import 'package:flutter/material.dart';

class AppSoftPalette {
  final String key;
  final String label;
  final Color seed;
  final Color accentLight;
  final Color accentDark;
  final Color bgLight;
  final Color cardLight;
  final Color bgDark;
  final Color cardDark;

  const AppSoftPalette({
    required this.key,
    required this.label,
    required this.seed,
    required this.accentLight,
    required this.accentDark,
    required this.bgLight,
    required this.cardLight,
    required this.bgDark,
    required this.cardDark,
  });
}

const Map<String, AppSoftPalette> softPalettes = <String, AppSoftPalette>{
  'verde': AppSoftPalette(
    key: 'verde',
    label: 'Verde Suave',
    seed: Color(0xFF6EE7B7),
    accentLight: Color(0xFF2E9E78),
    accentDark: Color(0xFF6EE7B7),
    bgLight: Color(0xFFF3FBF7),
    cardLight: Color(0xFFFCFEFD),
    bgDark: Color(0xFF101A17),
    cardDark: Color(0xFF172420),
  ),
  'azul': AppSoftPalette(
    key: 'azul',
    label: 'Azul Sereno',
    seed: Color(0xFF7DD3FC),
    accentLight: Color(0xFF3B82C4),
    accentDark: Color(0xFF7DD3FC),
    bgLight: Color(0xFFF3F8FD),
    cardLight: Color(0xFFFCFEFF),
    bgDark: Color(0xFF101722),
    cardDark: Color(0xFF172130),
  ),
  'coral': AppSoftPalette(
    key: 'coral',
    label: 'Coral Suave',
    seed: Color(0xFFFCA5A5),
    accentLight: Color(0xFFD46A74),
    accentDark: Color(0xFFFDA4AF),
    bgLight: Color(0xFFFDF5F6),
    cardLight: Color(0xFFFFFCFC),
    bgDark: Color(0xFF1C1316),
    cardDark: Color(0xFF261A1F),
  ),
  'rosa': AppSoftPalette(
    key: 'rosa',
    label: 'Rosa Blush',
    seed: Color(0xFFF9A8D4),
    accentLight: Color(0xFFC56696),
    accentDark: Color(0xFFF9A8D4),
    bgLight: Color(0xFFFDF4F9),
    cardLight: Color(0xFFFFFCFE),
    bgDark: Color(0xFF1B1319),
    cardDark: Color(0xFF251A23),
  ),
  'branco': AppSoftPalette(
    key: 'branco',
    label: 'Branco Pérola',
    seed: Color(0xFFCBD5E1),
    accentLight: Color(0xFF64748B),
    accentDark: Color(0xFFE2E8F0),
    bgLight: Color(0xFFFAFBFD),
    cardLight: Color(0xFFFFFFFF),
    bgDark: Color(0xFF141820),
    cardDark: Color(0xFF1C222D),
  ),
};

class PaletteChoice {
  final String key;
  final String label;
  final Color dotColor;

  const PaletteChoice({
    required this.key,
    required this.label,
    required this.dotColor,
  });
}

const List<PaletteChoice> paletteChoices = <PaletteChoice>[
  PaletteChoice(key: 'auto', label: 'Transição (5 cores)', dotColor: Color(0xFFF9A8D4)),
  PaletteChoice(key: 'azul', label: 'Azul Suave', dotColor: Color(0xFF7DD3FC)),
  PaletteChoice(key: 'coral', label: 'Vermelho/Coral Suave', dotColor: Color(0xFFFCA5A5)),
  PaletteChoice(key: 'verde', label: 'Verde Suave', dotColor: Color(0xFF6EE7B7)),
  PaletteChoice(key: 'rosa', label: 'Rosa Suave', dotColor: Color(0xFFF9A8D4)),
  PaletteChoice(key: 'branco', label: 'Branco Pérola', dotColor: Color(0xFFE2E8F0)),
];

String resolvePaletteKey(String paletteMode, int tabIndex) {
  if (paletteMode == 'auto') {
    switch (tabIndex) {
      case 0:
        return 'verde';
      case 1:
        return 'azul';
      case 2:
        return 'coral';
      case 3:
        return 'rosa';
      default:
        return 'branco';
    }
  }
  return softPalettes.containsKey(paletteMode) ? paletteMode : 'verde';
}

ThemeData buildSoftTheme(String paletteKey, Brightness brightness) {
  final p = softPalettes[paletteKey] ?? softPalettes['verde']!;
  final isDark = brightness == Brightness.dark;
  final accent = isDark ? p.accentDark : p.accentLight;
  final bg = isDark ? p.bgDark : p.bgLight;
  final cardBg = isDark ? p.cardDark : p.cardLight;

  final baseScheme = ColorScheme.fromSeed(
    seedColor: accent,
    brightness: brightness,
  );
  final scheme = baseScheme.copyWith(
    primary: accent,
    surface: cardBg,
    surfaceContainerHighest: isDark
        ? Color.lerp(cardBg, accent, 0.14)
        : Color.lerp(cardBg, accent, 0.09),
    surfaceContainerHigh: isDark
        ? Color.lerp(cardBg, accent, 0.10)
        : Color.lerp(cardBg, accent, 0.06),
  );

  return ThemeData(
    useMaterial3: true,
    brightness: brightness,
    colorScheme: scheme,
    scaffoldBackgroundColor: bg,
    cardTheme: CardTheme(
      color: cardBg,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: accent.withAlpha(isDark ? 42 : 48)),
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.transparent,
      elevation: 0,
      scrolledUnderElevation: 0,
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: cardBg,
      elevation: 0,
      indicatorColor: accent.withAlpha(isDark ? 55 : 44),
    ),
  );
}
