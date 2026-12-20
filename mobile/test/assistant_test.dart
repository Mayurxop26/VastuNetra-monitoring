import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:vastunetra_mobile/main.dart';
import 'package:vastunetra_mobile/screens/assistant_screen.dart';
import 'package:vastunetra_mobile/session.dart';

import 'fake_backend.dart';

void tall(WidgetTester tester) {
  tester.view.physicalSize = const Size(1260, 7200);
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
}

Map<String, dynamic> reply(String answer, {List<String> lines = const [], String? note, Map<String, dynamic>? confirm,
        Map<String, dynamic>? link, Map<String, dynamic> context = const {'intent': null}}) =>
    {
      'answer': answer, 'lines': lines, 'note': note, 'intent': 'project_progress', 'score': 0.9,
      'understood': 'project progress', 'project': null, 'area': null, 'sources': ['Progress roll-up'],
      'link': link, 'confirm': confirm, 'choices': [], 'context': context,
    };

void main() {
  setUp(() => TestWidgetsFlutterBinding.ensureInitialized());

  testWidgets('suggestions, a real answer with its warning, and the follow-up context', (tester) async {
    tall(tester);
    final backend = FakeBackend()
      ..json('GET /api/assistant/status', {'enabled': true, 'suggestions': ['Project progress', 'Budget summary']});
    final asked = <Map<String, dynamic>>[];
    backend.routes['POST /api/assistant/ask'] = (req) {
      asked.add(jsonDecode(req.body) as Map<String, dynamic>);
      return backend.reply(reply('Sai Residency: verified 11.2%, reported 25.6%.',
          lines: ['AI estimate 56.8%'], note: 'Requires manual verification – the AI figure is an estimate.',
          context: {'intent': 'project_progress', 'project_id': 1, 'area_id': null}));
    };
    final session = await loggedInSession(backend, user(roleProjectManager));
    await tester.pumpWidget(MaterialApp(home: AssistantScreen(session: session, standalone: true)));
    await tester.pumpAndSettle();

    await tester.tap(find.widgetWithText(OutlinedButton, 'Project progress'));
    await tester.pumpAndSettle();
    expect(asked.single['text'], 'Project progress');
    expect(find.text('Sai Residency: verified 11.2%, reported 25.6%.'), findsOneWidget);
    expect(find.textContaining('Requires manual verification'), findsOneWidget);
    expect(find.textContaining('From: Progress roll-up'), findsOneWidget);

    await tester.enterText(find.byType(TextField), 'and the kitchen?');
    await tester.tap(find.widgetWithText(FilledButton, 'Ask'));
    await tester.pumpAndSettle();
    expect(asked.last['context'], {'intent': 'project_progress', 'project_id': 1, 'area_id': null, 'reuse_area': false});
  });

  testWidgets('"Did you mean" Yes sends the suggested question type', (tester) async {
    tall(tester);
    final backend = FakeBackend()..json('GET /api/assistant/status', {'enabled': true, 'suggestions': []});
    final asked = <Map<String, dynamic>>[];
    backend.routes['POST /api/assistant/ask'] = (req) {
      final body = jsonDecode(req.body) as Map<String, dynamic>;
      asked.add(body);
      return backend.reply(body['intent'] == 'delays'
          ? reply('No delayed stages in Sai Residency.')
          : reply('Did you mean delayed stages?', confirm: {'intent': 'delays', 'question': 'Did you mean delayed stages?'}));
    };
    final session = await loggedInSession(backend, user(roleSiteEngineer));
    await tester.pumpWidget(MaterialApp(home: AssistantScreen(session: session, standalone: true)));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'anything overdue');
    await tester.tap(find.widgetWithText(FilledButton, 'Ask'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Yes'));
    await tester.pumpAndSettle();
    expect(asked.last['intent'], 'delays');
    expect(asked.last['text'], 'anything overdue');
    expect(find.text('No delayed stages in Sai Residency.'), findsOneWidget);
  });

  testWidgets('shows the server error, e.g. too many questions', (tester) async {
    tall(tester);
    final backend = FakeBackend()
      ..json('GET /api/assistant/status', {'enabled': true, 'suggestions': []})
      ..error('POST /api/assistant/ask', 429, 'RATE_LIMITED', 'Too many questions - please wait a minute.');
    final session = await loggedInSession(backend, user(roleWorker));
    await tester.pumpWidget(MaterialApp(home: AssistantScreen(session: session, standalone: true)));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'my payments');
    await tester.tap(find.widgetWithText(FilledButton, 'Ask'));
    await tester.pumpAndSettle();
    expect(find.text('Too many questions - please wait a minute.'), findsOneWidget);
  });

  testWidgets('staff get an Ask tab; workers an Ask VastuNetra button', (tester) async {
    tall(tester);
    final backend = FakeBackend()
      ..json('GET /api/projects', projectsReply)
      ..json('GET /api/reviews/inbox', {'items': []})
      ..json('GET /api/projects/meta', metaReply)
      ..json('GET /api/projects/1', projectReply)
      ..json('GET /api/assistant/status', {'enabled': true, 'suggestions': ['Photos waiting for me']});
    final session = await loggedInSession(backend, user(roleSiteEngineer));
    await tester.pumpWidget(VastuNetraApp(session: session));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ask'));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(OutlinedButton, 'Photos waiting for me'), findsOneWidget);

    final wb = FakeBackend()
      ..json('GET /api/me/submissions', {'items': []})
      ..json('GET /api/assistant/status', {'enabled': true, 'suggestions': ['My payments']});
    final ws = await loggedInSession(wb, user(roleWorker));
    await tester.pumpWidget(VastuNetraApp(key: const ValueKey('w'), session: ws));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ask VastuNetra'));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(OutlinedButton, 'My payments'), findsOneWidget);
  });
}
