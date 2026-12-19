import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:vastunetra_mobile/api/api_client.dart';
import 'package:vastunetra_mobile/api/vastu_api.dart';
import 'package:vastunetra_mobile/session.dart';

/// A 1×1 PNG, served for every protected image in tests.
final tinyPng = base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAIAAAA7ljmRAAAAE0lEQVR4nGM8Mc2GAQaY4Cx0DgA8agGgNoGxswAAAABJRU5ErkJggg==');

typedef Handler = http.Response Function(http.Request request);

/// Answers API calls with recorded reply shapes from the real backend. Tests change [routes].
class FakeBackend {
  final Map<String, Handler> routes = {};
  final List<http.Request> calls = [];

  void json(String route, Object body, {int status = 200}) =>
      routes[route] = (_) => http.Response(jsonEncode(body), status, headers: {'content-type': 'application/json'});

  void error(String route, int status, String code, String message, [Map<String, dynamic>? details]) => json(
        route,
        {
          'error': {'code': code, 'message': message, 'details': ?details}
        },
        status: status,
      );

  late final MockClient client = MockClient((request) async {
    calls.add(request);
    final path = request.url.path;
    final key = '${request.method} $path';
    final handler = routes[key];
    if (handler != null) return handler(request);
    if (request.method == 'GET' &&
        (path.endsWith('/file') || path.endsWith('/thumbnail') || path.endsWith('/heatmap') || path.endsWith('/aligned-previous'))) {
      return http.Response.bytes(tinyPng, 200, headers: {'content-type': 'image/png'});
    }
    return http.Response(jsonEncode({'error': {'code': 'NOT_FOUND', 'message': 'No fake for $key'}}), 404);
  });

  http.Response reply(Object body, {int status = 200}) =>
      http.Response(jsonEncode(body), status, headers: {'content-type': 'application/json'});

  int count(String route) => calls.where((c) => '${c.method} ${c.url.path}' == route).length;
}

Future<Session> loggedInSession(FakeBackend backend, Map<String, dynamic> user) async {
  final store = MemoryTokenStore();
  await store.write(ApiClient.keyServer, 'http://laptop:5000');
  await store.write(ApiClient.keyAccess, 'access');
  await store.write(ApiClient.keyRefresh, 'refresh');
  backend.json('GET /api/auth/me', {'user': user});
  final session = Session(VastuApi(ApiClient(store: store, httpClient: backend.client)));
  await session.restore();
  return session;
}

Map<String, dynamic> user(String role, {String name = 'Ravi Patil'}) =>
    {'id': 7, 'name': name, 'email': 'r@demo.vastunetra.test', 'role': role, 'is_active': true, 'phone': null};

final metaReply = {
  'stages': [
    {'stage': 'excavation', 'label': 'Excavation', 'default_weight': 5},
    {'stage': 'rcc_structure', 'label': 'RCC/Structure', 'default_weight': 20},
    {'stage': 'brickwork', 'label': 'Brickwork', 'default_weight': 15},
    {'stage': 'flooring', 'label': 'Flooring', 'default_weight': 12},
  ],
};

final projectsReply = {
  'items': [
    {
      'id': 1,
      'name': 'Sai Residency',
      'status': 'active',
      'location': 'Pune',
      'area_count': 2,
      'progress_percent': 42.5,
      'verified_progress_percent': 30.0,
      'delayed_stage_count': 1,
    }
  ],
  'total': 1,
};

final projectReply = {
  'project': {
    'id': 1,
    'name': 'Sai Residency',
    'status': 'active',
    'areas': [
      {'id': 11, 'name': 'Ground floor slab'},
      {'id': 12, 'name': 'Kitchen walls'},
    ],
  }
};

Map<String, dynamic> submission(int id, String step, {String? note}) => {
      'image': {
        'id': id,
        'area_name': 'Kitchen walls',
        'stage_label': 'Brickwork',
        'thumbnail_url': '/api/images/$id/thumbnail',
        'file_url': '/api/images/$id/file',
        'uploaded_at': '2026-12-16T19:02:43.010526+00:00',
        'status_note': note,
        'uploaded_by': {'id': 7, 'name': 'Ravi Patil'},
      },
      'project': {'id': 1, 'name': 'Sai Residency'},
      'workflow': {'step': step, 'label': 'Waiting', 'can_approve': step == 'site_review', 'steps': []},
    };

/// Recorded shape of `GET /comparisons/<id>/analysis` with a result.
Map<String, dynamic> analysisResult({double confidence = 0.8003, bool needsReview = false}) => {
      'comparison_id': 5,
      'comparison_status': 'analysed',
      'job': {'id': 9, 'status': 'completed', 'error': null},
      'result': {
        'id': 3,
        'detected_stage': 'flooring',
        'detected_stage_label': 'Flooring',
        'previous_detected_stage_label': 'RCC/Structure',
        'confidence': confidence,
        'confidence_threshold': 0.6,
        'needs_manual_review': needsReview,
        'progress_estimate': 71.0,
        'aligned_previous_url': '/api/analysis/results/3/aligned-previous',
        'heatmap_url': '/api/analysis/results/3/heatmap',
        'change_summary': {'changed_fraction': 0.5673, 'notes': ['floor: became darker (L -20.5).']},
        'warnings': [],
      },
    };

Map<String, dynamic> authenticityReply(int imageId, {String verdict = 'suspicious', bool canReview = true}) => {
      'image_id': imageId,
      'job': {'id': 4, 'status': 'completed'},
      'permissions': {'can_review': canReview, 'can_rerun': canReview, 'can_see_details': true},
      'report': {
        'id': 20 + imageId,
        'verdict': verdict,
        'verdict_label': verdict == 'authentic' ? 'Authentic' : 'Suspicious',
        'score': 0.51,
        'needs_review': verdict != 'authentic',
        'message': 'Requires manual verification',
        'review_status': verdict == 'authentic' ? 'not_required' : 'pending',
        'review_decision': null,
        'signals': [
          {
            'key': 'capture_upload_gap',
            'label': 'Capture vs upload time',
            'status': verdict == 'authentic' ? 'clear' : 'triggered',
            'explanation': 'Photo was taken 5776 days before it was uploaded.',
          }
        ],
      },
    };

/// A real (tiny) image, so Image.memory can show the picked photo.
Uint8List fakeJpeg() => Uint8List.fromList(tinyPng);
