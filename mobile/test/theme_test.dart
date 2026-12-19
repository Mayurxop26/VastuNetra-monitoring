import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:vastunetra_mobile/main.dart';
import 'package:vastunetra_mobile/session.dart';
import 'package:vastunetra_mobile/ui/theme.dart';

import 'fake_backend.dart';

void main() {
  setUp(() => VN.useDark(false));

  void phone(WidgetTester tester) {
    tester.view.physicalSize = const Size(1260, 2700);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
  }

  testWidgets('the theme saved on the account is used after login', (tester) async {
    phone(tester);
    final backend = FakeBackend()..json('GET /api/me/submissions', {'items': []});
    final session = await loggedInSession(backend, {...user(roleWorker), 'theme': 'dark'});
    await tester.pumpWidget(VastuNetraApp(session: session));
    await tester.pumpAndSettle();
    expect(VN.isDark, isTrue);
    final scaffold = tester.widget<Scaffold>(find.byType(Scaffold).first);
    expect(Theme.of(tester.element(find.byWidget(scaffold))).brightness, Brightness.dark);
  });

  testWidgets('a worker switches to dark mode and it is saved on the account', (tester) async {
    phone(tester);
    final backend = FakeBackend()..json('GET /api/me/submissions', {'items': []});
    backend.routes['PATCH /api/auth/me/preferences'] = (request) {
      final body = jsonDecode(request.body) as Map<String, dynamic>;
      return backend.reply({'user': {...user(roleWorker), 'theme': body['theme']}});
    };
    final session = await loggedInSession(backend, {...user(roleWorker), 'theme': 'light'});
    await tester.pumpWidget(VastuNetraApp(session: session));
    await tester.pumpAndSettle();
    expect(VN.isDark, isFalse);

    await tester.tap(find.byTooltip('Dark mode'));
    await tester.pumpAndSettle();
    expect(VN.isDark, isTrue);
    expect(session.theme, 'dark');
    expect(backend.count('PATCH /api/auth/me/preferences'), 1);
    expect(find.byTooltip('Light mode'), findsOneWidget);
    // still on the Worker home, with its big buttons
    expect(find.text('Take photo'), findsOneWidget);
  });

  testWidgets('if saving fails the phone keeps the choice', (tester) async {
    phone(tester);
    final backend = FakeBackend()..json('GET /api/me/submissions', {'items': []});
    backend.error('PATCH /api/auth/me/preferences', 500, 'INTERNAL_ERROR', 'Something went wrong.');
    final session = await loggedInSession(backend, {...user(roleWorker), 'theme': 'light'});
    await tester.pumpWidget(VastuNetraApp(session: session));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Dark mode'));
    await tester.pumpAndSettle();
    expect(VN.isDark, isTrue);
    expect(await session.api.client.store.read(Session.keyTheme), 'dark');
  });
}
