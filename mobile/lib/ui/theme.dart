import 'package:material_ui/material_ui.dart';

/// VastuNetra "Strata" design, the same as the website:
/// cement-grey ground, near-black ink, chalk blue only for focus and the AI marker,
/// and one building-material colour per construction stage.
/// The colour set for one mode. Light is the cement-and-graphite site look; dark is wet concrete at night.
class VNPalette {
  const VNPalette({
    required this.ground, required this.rail, required this.panel, required this.ink, required this.ink2,
    required this.muted, required this.line, required this.ruleStrong, required this.chalk, required this.onInk,
    required this.ok, required this.okBg, required this.warnFg, required this.warnBg, required this.badFg,
    required this.badBg, required this.infoBg, required this.stages,
  });

  final Color ground, rail, panel, ink, ink2, muted, line, ruleStrong, chalk, onInk;
  final Color ok, okBg, warnFg, warnBg, badFg, badBg, infoBg;
  final Map<String, Color> stages;

  static const light = VNPalette(
    ground: Color(0xFFEEEEEA), rail: Color(0xFFE2E3DE), panel: Color(0xFFFAFAF8), ink: Color(0xFF1B2326),
    ink2: Color(0xFF3A4346), muted: Color(0xFF5B6466), line: Color(0xFFD6D7D0), ruleStrong: Color(0xFFB9BBB3),
    chalk: Color(0xFF2652C0), onInk: Colors.white,
    ok: Color(0xFF2B6A4B), okBg: Color(0xFFE3ECE4), warnFg: Color(0xFF875A00), warnBg: Color(0xFFF3EAD3),
    badFg: Color(0xFFA3342A), badBg: Color(0xFFF4E1DD), infoBg: Color(0xFFE2E8F4),
    stages: {
      'excavation': Color(0xFF9A7653), 'foundation': Color(0xFFA2A39B), 'rcc_structure': Color(0xFF5D6C72),
      'brickwork': Color(0xFFB0513A), 'plastering': Color(0xFFD6CAA9), 'flooring': Color(0xFF678C85),
      'painting': Color(0xFFDBA42C), 'finishing': Color(0xFF2F3437),
    },
  );

  static const dark = VNPalette(
    ground: Color(0xFF151A1C), rail: Color(0xFF1C2225), panel: Color(0xFF1F2629), ink: Color(0xFFE6E8E3),
    ink2: Color(0xFFC4C9C4), muted: Color(0xFF98A09D), line: Color(0xFF343D41), ruleStrong: Color(0xFF4C565A),
    chalk: Color(0xFF7EA2FF), onInk: Color(0xFF151A1C),
    ok: Color(0xFF6CC49A), okBg: Color(0xFF19302A), warnFg: Color(0xFFE3B55A), warnBg: Color(0xFF33291A),
    badFg: Color(0xFFF08A7C), badBg: Color(0xFF3A2220), infoBg: Color(0xFF1D2740),
    stages: {
      'excavation': Color(0xFF9A7653), 'foundation': Color(0xFF8F9189), 'rcc_structure': Color(0xFF7D8E95),
      'brickwork': Color(0xFFC4654D), 'plastering': Color(0xFFD6CAA9), 'flooring': Color(0xFF7EA39C),
      'painting': Color(0xFFDBA42C), 'finishing': Color(0xFF9AA3A6),
    },
  );
}

/// VastuNetra "Strata" design, the same as the website. Colours come from the current mode
/// ([VN.isDark]); the app rebuilds every screen when the mode changes.
class VN {
  static VNPalette _p = VNPalette.light;
  static bool get isDark => identical(_p, VNPalette.dark);
  static void useDark(bool dark) => _p = dark ? VNPalette.dark : VNPalette.light;

  // ground and ink
  static Color get ground => _p.ground;
  static Color get rail => _p.rail;
  static Color get panel => _p.panel;
  static Color get ink => _p.ink;
  static Color get ink2 => _p.ink2;
  static Color get muted => _p.muted;
  static Color get line => _p.line;
  static Color get ruleStrong => _p.ruleStrong;

  /// Always dark, in both modes: the login band, the Worker header, photo labels.
  static const night = Color(0xFF1B2326);
  static const onNight = Colors.white;
  static const onInkMuted = Color(0xFFB9BEB8);

  /// Main actions are ink (inverted in dark mode); chalk blue marks focus, links and the AI estimate.
  static Color get primary => _p.ink;
  static Color get onPrimary => _p.onInk;
  static Color get chalk => _p.chalk;

  // status: a colour mark plus words, never colour alone
  static Color get ok => _p.ok;
  static Color get okFg => _p.ok;
  static Color get okBg => _p.okBg;
  static Color get warnFg => _p.warnFg;
  static Color get warnBg => _p.warnBg;
  static Color get badFg => _p.badFg;
  static Color get badBg => _p.badBg;
  static Color get infoFg => _p.chalk;
  static Color get infoBg => _p.infoBg;

  // radii: drawings, not bubbles
  static const double r1 = 3;
  static const double r2 = 6;

  static const font = 'Anek Latin';
  static const figures = 'Anek Latin Condensed';

  /// Stage order and material colours (excavation earth … finishing granite).
  static const stageOrder = [
    'excavation', 'foundation', 'rcc_structure', 'brickwork', 'plastering', 'flooring', 'painting', 'finishing',
  ];
  static Color stage(String? key) => _p.stages[key] ?? _p.muted;

  /// Big numbers: condensed, heavy, tabular.
  static TextStyle figure(double size, {Color? colour}) => TextStyle(
      fontFamily: figures, fontSize: size, color: colour ?? ink, height: 1.05, fontFeatures: const [FontFeature.tabularFigures()]);

  /// Theme for the current mode; call [useDark] first.
  static ThemeData theme() {
    final base = ThemeData(
      useMaterial3: true,
      fontFamily: font,
      colorScheme: ColorScheme.fromSeed(
        seedColor: ink,
        brightness: isDark ? Brightness.dark : Brightness.light,
        primary: ink,
        onPrimary: onPrimary,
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
      appBarTheme: AppBarTheme(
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
          foregroundColor: onPrimary,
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
          side: BorderSide(color: ruleStrong),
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
            OutlineInputBorder(borderRadius: BorderRadius.circular(r1), borderSide: BorderSide(color: ruleStrong)),
        focusedBorder:
            OutlineInputBorder(borderRadius: BorderRadius.circular(r1), borderSide: BorderSide(color: chalk, width: 2)),
      ),
      cardTheme: CardThemeData(
        color: panel,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(r2), side: BorderSide(color: line)),
      ),
      dividerTheme: DividerThemeData(color: line, thickness: 1, space: 1),
      progressIndicatorTheme: ProgressIndicatorThemeData(color: ink, linearTrackColor: rail),
      snackBarTheme: SnackBarThemeData(backgroundColor: ink, shape: shape1, behavior: SnackBarBehavior.floating),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: panel,
        surfaceTintColor: Colors.transparent,
        indicatorColor: rail,
        indicatorShape: shape1,
        labelTextStyle: WidgetStateProperty.all(const TextStyle(fontFamily: font, fontSize: 13, fontWeight: FontWeight.w600)),
      ),
      chipTheme: base.chipTheme.copyWith(shape: shape1, side: BorderSide(color: ruleStrong), backgroundColor: panel),
    );
  }
}
