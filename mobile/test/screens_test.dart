import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:vastunetra_mobile/api/api_client.dart';
import 'package:vastunetra_mobile/api/vastu_api.dart';
import 'package:vastunetra_mobile/main.dart';
import 'package:vastunetra_mobile/screens/ai_verification_screen.dart';
import 'package:vastunetra_mobile/screens/my_payments_screen.dart';
import 'package:vastunetra_mobile/screens/my_photos_screen.dart';
import 'package:vastunetra_mobile/screens/review_inbox_screen.dart';
import 'package:vastunetra_mobile/screens/photo_review_screen.dart';
import 'package:vastunetra_mobile/screens/take_photo_screen.dart';
import 'package:vastunetra_mobile/session.dart';

import 'fake_backend.dart';

/// A tall phone-shaped test screen (logical 420 × 2400) so whole lists are built.
void tall(WidgetTester tester) {
  tester.view.physicalSize = const Size(1260, 7200);
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
}

Widget app(Widget child) => MaterialApp(home: Scaffold(body: child));

Future<UploadFile?> fakePicker({required bool camera}) async => UploadFile('site.jpg', fakeJpeg());

void main() {
  setUp(() => TestWidgetsFlutterBinding.ensureInitialized());

  group('login', () {
    testWidgets('shows field messages, then logs a worker in to the big-button home', (tester) async {
      tall(tester);
      final backend = FakeBackend();
      final session = Session(VastuApi(ApiClient(store: MemoryTokenStore(), httpClient: backend.client)));
      await session.restore();
      await tester.pumpWidget(VastuNetraApp(session: session));
      await tester.pumpAndSettle();

      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pump();
      expect(find.text('Enter your email.'), findsOneWidget);
      expect(find.text('Enter your password.'), findsOneWidget);

      backend.json('POST /api/auth/login', {'user': user(roleWorker), 'access_token': 'a', 'refresh_token': 'r'});
      backend.json('GET /api/me/submissions', {'items': [submission(1, 'approved'), submission(2, 'site_review')]});
      await tester.enterText(find.widgetWithText(TextField, 'Server address'), '192.168.1.5:5000');
      await tester.enterText(find.widgetWithText(TextField, 'Email'), 'r@demo.vastunetra.test');
      await tester.enterText(find.widgetWithText(TextField, 'Password'), 'x');
      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pumpAndSettle();

      expect(find.text('Namaste, Ravi'), findsOneWidget);
      expect(find.text('Take photo'), findsOneWidget);
      expect(find.text('My payments'), findsOneWidget);
      expect(find.text('1 waiting'), findsOneWidget);
      // Workers never see the review or AI verification tabs.
      expect(find.text('To review'), findsNothing);
      expect(find.text('AI verification'), findsNothing);
      expect(session.api.client.server, 'http://192.168.1.5:5000');
    });

    testWidgets('shows the server message for wrong credentials and the password eye works', (tester) async {
      tall(tester);
      final backend = FakeBackend();
      backend.error('POST /api/auth/login', 401, 'INVALID_CREDENTIALS', 'Wrong email or password.');
      final session = Session(VastuApi(ApiClient(store: MemoryTokenStore(), httpClient: backend.client)));
      await session.restore();
      await tester.pumpWidget(VastuNetraApp(session: session));
      await tester.pumpAndSettle();

      await tester.enterText(find.widgetWithText(TextField, 'Server address'), 'laptop:5000');
      await tester.enterText(find.widgetWithText(TextField, 'Email'), 'a@b.test');
      await tester.enterText(find.widgetWithText(TextField, 'Password'), 'secret');
      expect(tester.widget<TextField>(find.widgetWithText(TextField, 'Password')).obscureText, isTrue);
      await tester.tap(find.byTooltip('Show password'));
      await tester.pump();
      expect(tester.widget<TextField>(find.widgetWithText(TextField, 'Password')).obscureText, isFalse);

      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pumpAndSettle();
      expect(find.text('Wrong email or password.'), findsOneWidget);
    });

    testWidgets('engineers get the Projects, To review and AI verification tabs', (tester) async {
      tall(tester);
      final backend = FakeBackend()
        ..json('GET /api/projects', projectsReply)
        ..json('GET /api/reviews/inbox', {'items': []})
        ..json('GET /api/projects/meta', metaReply)
        ..json('GET /api/projects/1', projectReply);
      final session = await loggedInSession(backend, user(roleSiteEngineer));
      await tester.pumpWidget(VastuNetraApp(session: session));
      await tester.pumpAndSettle();
      expect(find.text('Projects'), findsWidgets);
      expect(find.text('To review'), findsOneWidget);
      expect(find.text('AI verification'), findsOneWidget);
      expect(find.text('Sai Residency'), findsOneWidget);
      expect(find.text('1 overdue'), findsOneWidget);
    });
  });

  group('worker photo flow', () {
    testWidgets('project → area → stage → photo → send uploads to the chosen area', (tester) async {
      tall(tester);
      final backend = FakeBackend()
        ..json('GET /api/projects', projectsReply)
        ..json('GET /api/projects/1', projectReply)
        ..json('GET /api/projects/meta', metaReply)
        ..json('GET /api/images/rules', {'allowed_extensions': ['jpg', 'jpeg', 'png', 'webp'], 'max_bytes': 10485760})
        ..json('POST /api/areas/12/images', {
          'images': [],
          'comparison': {'id': 5},
          'warnings': ['Photo has no EXIF capture time – Requires manual verification'],
        }, status: 201);
      final session = await loggedInSession(backend, user(roleWorker));
      await tester.pumpWidget(app(TakePhotoScreen(session: session, picker: fakePicker)));
      await tester.pumpAndSettle();

      // One project → it is chosen automatically.
      expect(find.text('Where are you?'), findsOneWidget);
      await tester.tap(find.text('Kitchen walls'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Brickwork'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Open camera'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Send photo'));
      await tester.pumpAndSettle();

      expect(find.text('Photo sent'), findsOneWidget);
      expect(find.textContaining('Requires manual verification'), findsOneWidget);
      final upload = backend.calls.singleWhere((c) => c.url.path == '/api/areas/12/images');
      expect(latin1.decode(upload.bodyBytes), contains('brickwork'));
    });

    testWidgets('a photo without location is stopped before sending', (tester) async {
      tall(tester);
      final backend = FakeBackend()
        ..json('GET /api/projects', projectsReply)
        ..json('GET /api/projects/1', projectReply)
        ..json('GET /api/projects/meta', metaReply)
        ..json('GET /api/images/rules', {'allowed_extensions': ['jpg'], 'max_bytes': 10485760, 'gps_required': true});
      final session = await loggedInSession(backend, user(roleWorker));
      Future<UploadFile?> noGpsPicker({required bool camera}) async =>
          UploadFile('site.jpg', base64Decode('/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAIAAgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDmaKKK4D1D/9k='));
      await tester.pumpWidget(app(TakePhotoScreen(session: session, picker: noGpsPicker)));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Ground floor slab'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Excavation'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Photos without location are refused'), findsOneWidget);
      await tester.tap(find.text('Open camera'));
      await tester.pumpAndSettle();
      expect(find.textContaining('This photo has no location (GPS)'), findsOneWidget);
      expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton, 'Send photo')).onPressed, isNull);
      expect(backend.calls.where((c) => c.url.path == '/api/areas/11/images'), isEmpty);
    });

    testWidgets('a wrong file type is stopped before sending', (tester) async {
      tall(tester);
      final backend = FakeBackend()
        ..json('GET /api/projects', projectsReply)
        ..json('GET /api/projects/1', projectReply)
        ..json('GET /api/projects/meta', metaReply)
        ..json('GET /api/images/rules', {'allowed_extensions': ['jpg', 'png'], 'max_bytes': 100});
      final session = await loggedInSession(backend, user(roleWorker));
      Future<UploadFile?> gifPicker({required bool camera}) async => UploadFile('anim.gif', fakeJpeg());
      await tester.pumpWidget(app(TakePhotoScreen(session: session, picker: gifPicker)));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Ground floor slab'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Excavation'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Open camera'));
      await tester.pumpAndSettle();
      expect(find.textContaining('This file type is not allowed'), findsOneWidget);
      expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton, 'Send photo')).onPressed, isNull);
    });
  });

  group('photo review', () {
    FakeBackend reviewBackend({required double confidence, required bool needsReview}) => FakeBackend()
      ..json('GET /api/images/2/workflow', {
        'image_id': 2,
        'workflow': {
          'step': 'site_review',
          'label': 'Waiting for site review',
          'can_approve': true,
          'ai': {'state': 'done', 'comparison_id': 5},
          'steps': [
            {'key': 'uploaded', 'label': 'Uploaded', 'state': 'done'}
          ],
        },
        'ai_suggestion': {
          'available': true,
          'stage': 'flooring',
          'stage_label': 'Flooring',
          'suggested_status': 'in_progress',
          'confidence': confidence,
          'needs_manual_review': needsReview,
          'explanation': "The AI sees Flooring work; that stage is not started yet, so it suggests 'in progress'.",
        },
        'stages': [
          {'stage': 'rcc_structure', 'label': 'RCC/Structure', 'status': 'completed'},
          {'stage': 'flooring', 'label': 'Flooring', 'status': 'not_started'},
        ],
        'permissions': {'can_review': true, 'can_verify_stages': false},
      })
      ..json('GET /api/comparisons/5/analysis', analysisResult(confidence: confidence, needsReview: needsReview))
      ..json('GET /api/images/2/authenticity', authenticityReply(2, verdict: 'authentic', canReview: false));

    testWidgets('low confidence shows "Requires manual verification"', (tester) async {
      tall(tester);
      final backend = reviewBackend(confidence: 0.55, needsReview: true);
      final session = await loggedInSession(backend, user(roleSiteEngineer));
      await tester.pumpWidget(MaterialApp(home: PhotoReviewScreen(session: session, imageId: 2)));
      await tester.pumpAndSettle();
      expect(find.text('Flooring'), findsWidgets);
      expect(find.text('55%'), findsOneWidget);
      expect(find.text('Requires manual verification'), findsOneWidget);
      expect(find.text('Authentic'), findsOneWidget);
    });

    testWidgets('high confidence has no warning; reject needs a note; approve sends the ticked stage change', (tester) async {
      tall(tester);
      final backend = reviewBackend(confidence: 0.8003, needsReview: false);
      Map<String, dynamic>? sent;
      backend.routes['POST /api/images/2/review'] = (request) {
        sent = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(jsonEncode({'image': {}, 'workflow': {}}), 200);
      };
      final session = await loggedInSession(backend, user(roleSiteEngineer));
      await tester.pumpWidget(MaterialApp(home: PhotoReviewScreen(session: session, imageId: 2)));
      await tester.pumpAndSettle();
      expect(find.text('80%'), findsOneWidget);
      expect(find.text('Requires manual verification'), findsNothing);

      await tester.tap(find.text('Reject'));
      await tester.pump();
      expect(find.textContaining('Write why the photo is rejected'), findsOneWidget);
      expect(sent, isNull);

      await tester.tap(find.text('Also update the stage'));
      await tester.pump();
      // "Verified" is offered only to PM/Admin.
      expect(find.text('Verified'), findsNothing);
      await tester.tap(find.text('Approve'));
      await tester.pumpAndSettle();
      expect(sent, {
        'decision': 'approved',
        'note': null,
        'stage_update': {'stage': 'flooring', 'status': 'in_progress'},
      });
    });
  });

  group('AI verification', () {
    testWidgets('compares the camera photo with the database photo, then polls until the real result arrives', (tester) async {
      tall(tester);
      final backend = FakeBackend()
        ..json('GET /api/projects', projectsReply)
        ..json('GET /api/projects/1', projectReply)
        ..json('GET /api/projects/meta', metaReply)
        ..json('GET /api/areas/11/baseline', {
          'image': {'id': 1, 'stage': 'foundation', 'stage_label': 'Foundation', 'uploaded_at': '2026-12-01T10:00:00',
              'thumbnail_url': '/api/images/1/thumbnail'},
          'reason': null,
        })
        ..json('POST /api/areas/11/images', {
          'images': [],
          'comparison': {
            'id': 5,
            'previous_image': {'id': 1},
            'current_image': {'id': 2},
          },
          'warnings': [],
        }, status: 201)
        ..json('GET /api/images/1/authenticity', authenticityReply(1, verdict: 'authentic'))
        ..json('GET /api/images/2/authenticity', authenticityReply(2));
      var polls = 0;
      backend.routes['GET /api/comparisons/5/analysis'] = (_) {
        polls++;
        final body = polls < 3
            ? {'comparison_id': 5, 'comparison_status': 'pending_analysis', 'job': {'status': 'queued'}, 'result': null}
            : analysisResult(confidence: 0.55, needsReview: true);
        return http.Response(jsonEncode(body), 200);
      };
      final session = await loggedInSession(backend, user(roleProjectManager));
      final picks = <bool>[];
      Future<UploadFile?> recordingPicker({required bool camera}) async {
        picks.add(camera);
        return fakePicker(camera: camera);
      }
      await tester.pumpWidget(app(AiVerificationScreen(
          session: session, picker: recordingPicker, pollEvery: const Duration(milliseconds: 10), workerHintAfter: Duration.zero)));
      await tester.pumpAndSettle();

      expect(find.text('Choose the area'), findsOneWidget);
      await tester.tap(find.byType(DropdownButtonFormField<int>).last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Ground floor slab').last);
      await tester.pumpAndSettle();
      await tester.tap(find.byType(DropdownButtonFormField<String>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('RCC/Structure').last);
      await tester.pumpAndSettle();
      expect(find.text('Take the current photo to continue'), findsOneWidget);
      expect(find.text('Previous · from database'), findsOneWidget);
      expect(find.text('Foundation · 1/12/2026'), findsOneWidget);
      expect(find.text('Previous image'), findsNothing);              // nothing to upload for the previous side

      await tester.tap(find.text('Current image'));
      await tester.pumpAndSettle();
      expect(find.text('Choose from gallery'), findsNothing);
      expect(picks, [true]);                                          // straight to the camera
      await tester.tap(find.text('Run AI verification'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 5));
      expect(find.text('Waiting for the AI worker…'), findsOneWidget);
      expect(find.textContaining('flask ai-worker'), findsOneWidget);

      await tester.pump(const Duration(milliseconds: 50));
      await tester.pumpAndSettle();
      expect(polls, 3);
      expect(find.text('AI analysis done'), findsOneWidget);
      expect(find.text('Flooring'), findsOneWidget);
      expect(find.text('Requires manual verification'), findsWidgets);
      expect(find.text('Suspicious'), findsOneWidget);
      final upload = backend.calls.singleWhere((c) => c.url.path == '/api/areas/11/images');
      final body = latin1.decode(upload.bodyBytes);
      expect(body, isNot(contains('name="previous"')));
      expect(body, contains('name="current"'));
    });

    testWidgets('a failed analysis says so and shows no result', (tester) async {
      tall(tester);
      final backend = FakeBackend()
        ..json('GET /api/projects', projectsReply)
        ..json('GET /api/projects/1', projectReply)
        ..json('GET /api/projects/meta', metaReply)
        ..json('GET /api/areas/11/baseline', {
          'image': {'id': 1, 'stage': 'foundation', 'stage_label': 'Foundation', 'uploaded_at': '2026-12-01T10:00:00',
              'thumbnail_url': '/api/images/1/thumbnail'},
          'reason': null,
        })
        ..json('POST /api/areas/11/images', {
          'images': [],
          'comparison': {'id': 5, 'previous_image': {'id': 1}, 'current_image': {'id': 2}},
          'warnings': [],
        }, status: 201)
        ..json('GET /api/comparisons/5/analysis', {
          'comparison_id': 5,
          'comparison_status': 'failed',
          'job': {'status': 'failed', 'error': 'Model not loaded'},
          'result': null,
        })
        ..json('GET /api/images/1/authenticity', authenticityReply(1, verdict: 'authentic'))
        ..json('GET /api/images/2/authenticity', authenticityReply(2, verdict: 'authentic'));
      final session = await loggedInSession(backend, user(roleSiteEngineer));
      await tester.pumpWidget(app(AiVerificationScreen(session: session, picker: fakePicker, pollEvery: const Duration(milliseconds: 10))));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(DropdownButtonFormField<int>).last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Ground floor slab').last);
      await tester.pumpAndSettle();
      await tester.tap(find.byType(DropdownButtonFormField<String>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Flooring').last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Current image'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Run AI verification'));
      await tester.pumpAndSettle();
      expect(find.textContaining('The AI analysis failed: Model not loaded'), findsOneWidget);
      expect(find.text('Go to review'), findsNothing);
      expect(find.byType(LinearProgressIndicator), findsNothing);
    });
  });

  testWidgets('AI verification cannot run while the area has no approved photo', (tester) async {
    tall(tester);
    final backend = FakeBackend()
      ..json('GET /api/projects', projectsReply)
      ..json('GET /api/projects/1', projectReply)
      ..json('GET /api/projects/meta', metaReply)
      ..json('GET /api/areas/11/baseline', {'image': null, 'reason': 'No approved baseline image for this area yet.'});
    final session = await loggedInSession(backend, user(roleSiteEngineer));
    await tester.pumpWidget(app(AiVerificationScreen(session: session, picker: fakePicker)));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<int>).last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ground floor slab').last);
    await tester.pumpAndSettle();
    expect(find.textContaining('No approved photo for this area yet'), findsOneWidget);
    expect(find.text('This area needs an approved photo first'), findsOneWidget);
    expect(tester.widget<FilledButton>(find.byType(FilledButton)).onPressed, isNull);
  });

  group('lists', () {
    testWidgets('My photos shows each status and the rejection reason', (tester) async {
      tall(tester);
      final backend = FakeBackend()
        ..json('GET /api/me/submissions', {
          'items': [
            submission(1, 'approved'),
            submission(2, 'rejected', note: 'Photo is blurred, please retake from the door'),
            submission(3, 'ai_analysis'),
          ]
        });
      final session = await loggedInSession(backend, user(roleWorker));
      await tester.pumpWidget(MaterialApp(home: MyPhotosScreen(session: session)));
      await tester.pumpAndSettle();
      expect(find.text('Approved'), findsOneWidget);
      expect(find.text('Retake needed'), findsOneWidget);
      expect(find.text('AI checking'), findsOneWidget);
      expect(find.textContaining('Photo is blurred'), findsOneWidget);
    });

    testWidgets('My payments shows totals in rupees', (tester) async {
      tall(tester);
      final backend = FakeBackend()
        ..json('GET /api/finance/my-payments', {
          'currency': 'INR',
          'approved_total': '18500.00',
          'pending_total': '1234567.50',
          'items': [
            {
              'id': 1,
              'date': '2026-12-10',
              'project': {'id': 1, 'name': 'Sai Residency'},
              'days': '5',
              'rate': '700.00',
              'amount': '3500.00',
              'status': 'approved',
              'payment_mode_label': 'UPI',
            }
          ],
        });
      final session = await loggedInSession(backend, user(roleWorker));
      await tester.pumpWidget(MaterialApp(home: MyPaymentsScreen(session: session)));
      await tester.pumpAndSettle();
      expect(find.text('₹18,500.00'), findsOneWidget);
      expect(find.text('₹12,34,567.50'), findsOneWidget);
      expect(find.text('₹3,500.00'), findsOneWidget);
      expect(find.text('Paid'), findsWidgets);
    });

    testWidgets('the review inbox shows the AI stage and the authenticity verdict', (tester) async {
      tall(tester);
      final item = submission(2, 'site_review')
        ..['ai_suggestion'] = {'available': true, 'stage_label': 'Flooring', 'confidence': 0.8003, 'needs_manual_review': false};
      (item['workflow'] as Map<String, dynamic>)['authenticity'] = {'verdict': 'suspicious', 'verdict_label': 'Suspicious'};
      final backend = FakeBackend()..json('GET /api/reviews/inbox', {'items': [item]});
      final session = await loggedInSession(backend, user(roleSiteEngineer));
      await tester.pumpWidget(app(ReviewInboxScreen(session: session)));
      await tester.pumpAndSettle();
      expect(find.text('1 photo waiting'), findsOneWidget);
      expect(find.text('AI: Flooring 80%'), findsOneWidget);
      expect(find.text('Suspicious'), findsOneWidget);
    });
  });
}
