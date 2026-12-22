import 'api_client.dart';

typedef Json = Map<String, dynamic>;

/// The endpoints the app uses. Same API as the website; no mobile-only endpoints.
class VastuApi {
  VastuApi(this.client);

  final ApiClient client;

  // ----- auth
  Future<Json> login(String email, String password) async =>
      await client.post('/auth/login', {'email': email, 'password': password}) as Json;
  Future<Json> me() async => (await client.get('/auth/me') as Json)['user'] as Json;
  /// Own display settings (colour theme), shared with the website.
  Future<Json> setPreferences(Json prefs) async =>
      (await client.patch('/auth/me/preferences', prefs) as Json)['user'] as Json;
  Future<void> logout(String? refreshToken) async =>
      client.post('/auth/logout', {'refresh_token': refreshToken});

  // ----- projects
  Future<List<Json>> projects() async =>
      ((await client.get('/projects', query: {'per_page': 100}) as Json)['items'] as List).cast<Json>();
  Future<Json> project(int id) async => (await client.get('/projects/$id') as Json)['project'] as Json;
  Future<Json> meta() async => await client.get('/projects/meta') as Json;
  Future<Json> dashboard() async => await client.get('/dashboard') as Json;

  // ----- photos
  Future<Json> imageRules() async => await client.get('/images/rules') as Json;

  /// The photo a new photo of this area is compared with: {image: {...} | null, reason}.
  Future<Json> baseline(int areaId) async => await client.get('/areas/$areaId/baseline') as Json;

  /// Upload a current photo (and optionally the previous one) to an area. Returns
  /// {images, comparison, comparison_reason, paired_with, warnings}.
  Future<Json> upload(int areaId,
      {required String stage, String? previousStage, required UploadFile current, UploadFile? previous}) async {
    final fields = {'stage': stage, if (previous != null) 'previous_stage': previousStage ?? stage};
    final files = {'current': current, 'previous': ?previous};
    return await client.multipart('/areas/$areaId/images', fields, files) as Json;
  }

  Future<Json> mySubmissions() async => await client.get('/me/submissions', query: {'per_page': 50}) as Json;

  // ----- review (Site Engineer and up)
  Future<Json> reviewInbox() async => await client.get('/reviews/inbox') as Json;
  Future<Json> workflow(int imageId) async => await client.get('/images/$imageId/workflow') as Json;
  Future<Json> review(int imageId, {required bool approve, String? note, Json? stageUpdate}) async =>
      await client.post('/images/$imageId/review', {
        'decision': approve ? 'approved' : 'rejected',
        'note': (note == null || note.trim().isEmpty) ? null : note.trim(),
        'stage_update': stageUpdate,
      }) as Json;

  // ----- AI results
  Future<Json> analysis(int comparisonId) async => await client.get('/comparisons/$comparisonId/analysis') as Json;
  Future<Json> authenticity(int imageId) async => await client.get('/images/$imageId/authenticity') as Json;

  /// PM/Admin decision on a suspicious photo (reject needs a note; the photo is then flagged).
  Future<Json> reviewAuthenticity(int reportId, {required bool approve, String? note}) async =>
      await client.post('/authenticity/reports/$reportId/review', {
        'decision': approve ? 'approved' : 'rejected',
        'note': (note == null || note.trim().isEmpty) ? null : note.trim(),
      }) as Json;

  // ----- money
  Future<Json> myPayments() async => await client.get('/finance/my-payments') as Json;

  // ----- Ask VastuNetra (English text assistant; read-only, answers only from real data)
  Future<Json> assistantStatus() async => await client.get('/assistant/status') as Json;
  Future<Json> assistantAsk(String text, {Json? context, String? intent}) async =>
      await client.post('/assistant/ask', {'text': text, 'context': context, 'intent': intent}) as Json;
}
