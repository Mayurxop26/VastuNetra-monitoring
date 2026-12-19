import 'package:material_ui/material_ui.dart';

/// VastuNetra "Strata" design, the same as the website:
/// cement-grey ground, near-black ink, chalk blue only for focus and the AI marker,
/// and one building-material colour per construction stage.
class VN {
  // ground and ink
  static const ground = Color(0xFFEEEEEA);
  static const rail = Color(0xFFE2E3DE);
  static const panel = Color(0xFFFAFAF8);
  static const ink = Color(0xFF1B2326);
  static const ink2 = Color(0xFF3A4346);
  static const muted = Color(0xFF5B6466);
  static const line = Color(0xFFD6D7D0);
  static const ruleStrong = Color(0xFFB9BBB3);
  static const onInkMuted = Color(0xFFB9BEB8);

  /// Main actions are ink; chalk blue marks focus, links and the AI estimate.
  static const primary = ink;
  static const onPrimary = Colors.white;
  static const chalk = Color(0xFF2652C0);

  // status: a colour mark plus words, never colour alone
  static const ok = Color(0xFF2B6A4B);
  static const okFg = Color(0xFF2B6A4B);
  static const okBg = Color(0xFFE3ECE4);
  static const warnFg = Color(0xFF875A00);
  static const warnBg = Color(0xFFF3EAD3);
  static const badFg = Color(0xFFA3342A);
  static const badBg = Color(0xFFF4E1DD);
  static const infoFg = chalk;
  static const infoBg = Color(0xFFE2E8F4);

  // radii: drawings, not bubbles
  static const double r1 = 3;
  static const double r2 = 6;

  static const font = 'Anek Latin';
  static const figures = 'Anek Latin Condensed';

  /// Stage order and material colours (excavation earth … finishing granite).
  static const stageOrder = [
    'excavation', 'foundation', 'rcc_structure', 'brickwork', 'plastering', 'flooring', 'painting', 'finishing',
  ];
  static const stageColour = {
    'excavation': Color(0xFF9A7653),
    'foundation': Color(0xFFA2A39B),
    'rcc_structure': Color(0xFF5D6C72),
    'brickwork': Color(0xFFB0513A),
    'plastering': Color(0xFFD6CAA9),
    'flooring': Color(0xFF678C85),
    'painting': Color(0xFFDBA42C),
    'finishing': Color(0xFF2F3437),
  };
  static Color stage(String? key) => stageColour[key] ?? muted;

  /// Big numbers: condensed, heavy, tabular.
  static TextStyle figure(double size, {Color colour = ink}) => TextStyle(
      fontFamily: figures, fontSize: size, color: colour, height: 1.05, fontFeatures: const [FontFeature.tabularFigures()]);

  static ThemeData theme() {
    final base = ThemeData(
      useMaterial3: true,
      fontFamily: font,
      colorScheme: ColorScheme.fromSeed(
        seedColor: ink,
        primary: ink,
        onPrimary: Colors.white,
        secondary: chalk,
        surface: panel,
        onSurface: ink,
        error: badFg,
      ),
      scaffoldBackgroundColor: ground,
    );
    final shape1 = RoundedRectangleBorder(borderRadius: BorderRadius.circular(r1));
    return base.copyWith(
      textTheme: base.textTheme.apply(bodyColor: ink, displayColor: ink),
      appBarTheme: const AppBarTheme(
        backgroundColor: panel,
        foregroundColor: ink,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        shape: Border(bottom: BorderSide(color: line)),
        titleTextStyle: TextStyle(fontFamily: font, fontSize: 20, fontWeight: FontWeight.w700, color: ink),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: ink,
          foregroundColor: Colors.white,
          disabledBackgroundColor: rail,
          disabledForegroundColor: muted,
          minimumSize: const Size(64, 52),
          textStyle: const TextStyle(fontFamily: font, fontSize: 16, fontWeight: FontWeight.w600),
          shape: shape1,
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: ink,
          backgroundColor: panel,
          minimumSize: const Size(64, 52),
          side: const BorderSide(color: ruleStrong),
          textStyle: const TextStyle(fontFamily: font, fontSize: 16, fontWeight: FontWeight.w600),
          shape: shape1,
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(foregroundColor: chalk, shape: shape1,
            textStyle: const TextStyle(fontFamily: font, fontSize: 15, fontWeight: FontWeight.w600)),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: panel,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(r1)),
        enabledBorder:
            OutlineInputBorder(borderRadius: BorderRadius.circular(r1), borderSide: const BorderSide(color: ruleStrong)),
        focusedBorder:
            OutlineInputBorder(borderRadius: BorderRadius.circular(r1), borderSide: const BorderSide(color: chalk, width: 2)),
      ),
      cardTheme: CardThemeData(
        color: panel,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(r2), side: const BorderSide(color: line)),
      ),
      dividerTheme: const DividerThemeData(color: line, thickness: 1, space: 1),
      progressIndicatorTheme: const ProgressIndicatorThemeData(color: ink, linearTrackColor: rail),
      snackBarTheme: SnackBarThemeData(backgroundColor: ink, shape: shape1, behavior: SnackBarBehavior.floating),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: panel,
        surfaceTintColor: Colors.transparent,
        indicatorColor: rail,
        indicatorShape: shape1,
        labelTextStyle: WidgetStateProperty.all(const TextStyle(fontFamily: font, fontSize: 13, fontWeight: FontWeight.w600)),
      ),
      chipTheme: base.chipTheme.copyWith(shape: shape1, side: const BorderSide(color: ruleStrong), backgroundColor: panel),
    );
  }
}
