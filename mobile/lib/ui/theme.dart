import 'package:material_ui/material_ui.dart';

/// VastuNetra colours: slate + amber, the same as the website and the redesign prototype.
class VN {
  static const slate = Color(0xFF1E2530);
  static const slate2 = Color(0xFF2B3442);
  static const amber = Color(0xFFE8A33D);
  static const onAmber = Color(0xFF2A1A03);
  static const ground = Color(0xFFF4F5F7);
  static const line = Color(0xFFE4E7EC);
  static const muted = Color(0xFF5B6472);
  static const ink = Color(0xFF1E2530);

  static const okBg = Color(0xFFE3F5E1);
  static const okFg = Color(0xFF1F5C1A);
  static const ok = Color(0xFF2F7A2C);
  static const warnBg = Color(0xFFFFF1D6);
  static const warnFg = Color(0xFF7A4A02);
  static const badBg = Color(0xFFFDE4E4);
  static const badFg = Color(0xFF9B1C1C);
  static const infoBg = Color(0xFFDCEEFF);
  static const infoFg = Color(0xFF0B4A85);

  static ThemeData theme() {
    final base = ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(seedColor: amber, primary: amber, onPrimary: onAmber, surface: Colors.white),
      scaffoldBackgroundColor: ground,
    );
    return base.copyWith(
      appBarTheme: const AppBarTheme(
        backgroundColor: slate,
        foregroundColor: Colors.white,
        elevation: 0,
        centerTitle: false,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: amber,
          foregroundColor: onAmber,
          minimumSize: const Size(64, 52),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: ink,
          minimumSize: const Size(64, 52),
          side: const BorderSide(color: Color(0xFFC9CED6)),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFC9CED6))),
        focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: amber, width: 2)),
      ),
      cardTheme: CardThemeData(
        color: Colors.white,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16), side: const BorderSide(color: line)),
      ),
      navigationBarTheme: const NavigationBarThemeData(indicatorColor: Color(0xFFFBE3BA)),
    );
  }
}
