import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:vastunetra_mobile/ui/strata.dart';
import 'package:vastunetra_mobile/ui/theme.dart';

Widget _wrap(Widget child) => MaterialApp(theme: VN.theme(), home: Scaffold(body: Padding(padding: const EdgeInsets.all(16), child: child)));

void main() {
  testWidgets('stage bar names every stage and its status for screen readers', (tester) async {
    await tester.pumpWidget(_wrap(const StageStrata(stages: [
      {'stage': 'excavation', 'label': 'Excavation', 'status': 'verified', 'weight_percent': 5},
      {'stage': 'foundation', 'label': 'Foundation', 'status': 'in_progress', 'weight_percent': 10},
      {'stage': 'rcc_structure', 'label': 'RCC/Structure', 'status': 'not_started', 'weight_percent': 20},
    ])));
    expect(find.bySemanticsLabel(RegExp('Excavation: verified, Foundation: in progress, RCC/Structure: not started')),
        findsOneWidget);
    // caption names the stage being worked on
    expect(find.text('Foundation'), findsOneWidget);
  });

  testWidgets('progress line shows a dash for missing values, never 0', (tester) async {
    await tester.pumpWidget(_wrap(const LevelLine(verified: 11.2, reported: null)));
    expect(find.text('11.2%'), findsOneWidget);
    expect(find.text('–'), findsOneWidget);
    expect(find.text('AI estimate'), findsNothing);
    await tester.pumpWidget(_wrap(const LevelLine(verified: 10, reported: 25, ai: 42.5, aiNeedsReview: true)));
    expect(find.text('10%'), findsOneWidget);
    expect(find.text('42.5%'), findsOneWidget);
    expect(find.bySemanticsLabel(RegExp('AI estimate 42.5%')), findsOneWidget);
  });
}
