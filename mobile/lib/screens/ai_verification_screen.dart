import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/ai_widgets.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';
import 'photo_picker.dart';
import 'photo_review_screen.dart';

/// Current photo (camera only) → normal upload → compared with the area's latest approved photo from the
/// database → the real AI result on the same screen (same flow as the website's AI Verification page).
class AiVerificationScreen extends StatefulWidget {
  const AiVerificationScreen({
    super.key,
    required this.session,
    this.picker = pickPhoto,
    this.pollEvery = const Duration(seconds: 3),
    this.workerHintAfter = const Duration(seconds: 60),
  });

  final Session session;
  final PhotoPicker picker;
  final Duration pollEvery;
  final Duration workerHintAfter;

  @override
  State<AiVerificationScreen> createState() => _AiVerificationScreenState();
}

enum _Phase { choose, uploading, waiting, done, failed }

class _AiVerificationScreenState extends State<AiVerificationScreen> {
  VastuApi get api => widget.session.api;

  List<Json>? _projects;
  List<Json> _stages = [];
  Json? _project;
  int? _areaId;
  String? _stage;
  Json? _baseline; // {image, reason} from the server; null while loading or before an area is chosen
  String? _baselineError;
  UploadFile? _current;

  _Phase _phase = _Phase.choose;
  String? _error;
  Json? _upload;
  Json? _job;
  Json? _result;
  Timer? _timer;
  DateTime? _waitStarted;
  bool _showWorkerHint = false;

  @override
  void initState() {
    super.initState();
    _start();
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _start() async {
    try {
      final results = await Future.wait([api.projects(), api.meta()]);
      if (!mounted) return;
      setState(() {
        _projects = (results[0] as List<Json>).where((p) => p['status'] != 'cancelled').toList();
        _stages = ((results[1] as Json)['stages'] as List).cast<Json>();
        _error = null;
      });
      if (_projects!.length == 1) await _chooseProject(_projects!.first['id'] as int);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _chooseProject(int id) async {
    try {
      final p = await api.project(id);
      if (mounted) {
        setState(() {
          _project = p;
          _areaId = null;
          _baseline = null;
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _chooseArea(int? id) async {
    setState(() {
      _areaId = id;
      _baseline = null;
      _baselineError = null;
    });
    if (id == null) return;
    try {
      final b = await api.baseline(id);
      if (mounted && _areaId == id) setState(() => _baseline = b);
    } on ApiException catch (e) {
      if (mounted && _areaId == id) setState(() => _baselineError = e.message);
    }
  }

  String? get _missing {
    if (_project == null) return 'Choose a project first';
    if (_areaId == null) return 'Choose the area';
    if (_baseline == null) return 'Loading the previous photo…';
    if (_baseline!['image'] == null) return 'This area needs an approved photo first';
    if (_stage == null) return 'Choose the stage in the photo';
    if (_current == null) return 'Take the current photo to continue';
    return null;
  }

  Future<void> _run() async {
    if (_missing != null) return;
    setState(() {
      _phase = _Phase.uploading;
      _error = null;
    });
    try {
      // Only the current photo is sent; the server compares it with the latest approved photo of the area.
      final upload = await api.upload(_areaId!, stage: _stage!, current: _current!);
      final comparison = upload['comparison'] as Json?;
      if (comparison == null) {
        setState(() {
          _phase = _Phase.failed;
          _error = upload['comparison_reason'] as String? ?? 'No comparison was created.';
        });
        return;
      }
      setState(() {
        _upload = upload;
        _phase = _Phase.waiting;
        _waitStarted = DateTime.now();
      });
      _poll();
    } on ApiException catch (e) {
      setState(() {
        _phase = _Phase.choose;
        _error = e.fieldError('current') ?? e.message;
      });
    }
  }

  Future<void> _poll() async {
    final comparison = _upload!['comparison'] as Json;
    try {
      final data = await api.analysis(comparison['id'] as int);
      if (!mounted) return;
      final job = data['job'] as Json?;
      final result = data['result'] as Json?;
      setState(() {
        _job = job;
        _showWorkerHint = job?['status'] == 'queued' &&
            DateTime.now().difference(_waitStarted!) >= widget.workerHintAfter;
      });
      if (result != null) {
        setState(() {
          _result = result;
          _phase = _Phase.done;
        });
        return;
      }
      if (job?['status'] == 'failed' || data['comparison_status'] == 'failed') {
        setState(() {
          _phase = _Phase.failed;
          _error = 'The AI analysis failed: ${job?['error'] ?? 'unknown error'}. No result was saved.';
        });
        return;
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
    _timer = Timer(widget.pollEvery, _poll);
  }

  void _reset() {
    _timer?.cancel();
    setState(() {
      _phase = _Phase.choose;
      _current = null;
      _upload = null;
      _job = null;
      _result = null;
      _error = null;
      _showWorkerHint = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    return ListView(padding: const EdgeInsets.all(16), children: [
      const Text('AI verification', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
      const SizedBox(height: 4),
      Text('Take a photo of the area. It is compared with the last approved photo from the database; the AI finds '
          'the stage, its confidence and what changed.',
          style: TextStyle(color: VN.muted)),
      const SizedBox(height: 14),
      if (_phase == _Phase.choose) ..._form() else ..._progress(),
    ]);
  }

  List<Widget> _form() {
    final areas = (_project?['areas'] as List? ?? const []).cast<Json>();
    final missing = _missing;
    return [
      if (_error != null) ...[ErrorBox(_error!, onRetry: _projects == null ? _start : null), const SizedBox(height: 12)],
      if (_projects == null && _error == null) const Center(child: CircularProgressIndicator()),
      if (_projects != null) ...[
        DropdownButtonFormField<int>(
          initialValue: _project?['id'] as int?,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Project'),
          items: [for (final p in _projects!) DropdownMenuItem(value: p['id'] as int, child: Text(p['name'] as String))],
          onChanged: (v) => v == null ? null : _chooseProject(v),
        ),
        const SizedBox(height: 12),
        DropdownButtonFormField<int>(
          key: ValueKey('area-${_project?['id']}'),
          initialValue: _areaId,
          isExpanded: true,
          decoration: InputDecoration(labelText: 'Area', helperText: _project != null && areas.isEmpty ? 'This project has no areas.' : null),
          items: [for (final a in areas) DropdownMenuItem(value: a['id'] as int, child: Text(a['name'] as String))],
          onChanged: _chooseArea,
        ),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(
          initialValue: _stage,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Stage shown in the photo'),
          items: [for (final s in _stages) DropdownMenuItem(value: s['stage'] as String, child: Text(s['label'] as String))],
          onChanged: (v) => setState(() => _stage = v),
        ),
        const SizedBox(height: 16),
        Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Expanded(child: _ReferenceSlot(api: api, areaChosen: _areaId != null, baseline: _baseline, error: _baselineError)),
          const SizedBox(width: 12),
          Expanded(child: _PhotoSlot(label: 'Current image', file: _current, picker: widget.picker, onPicked: (f) => setState(() => _current = f))),
        ]),
        const SizedBox(height: 16),
        FilledButton.icon(
          onPressed: missing == null ? _run : null,
          icon: const Icon(Icons.auto_awesome),
          label: Text(missing ?? 'Run AI verification'),
        ),
        const SizedBox(height: 8),
        Text('The photo is taken with the camera, saved to the project like a normal upload and goes through the usual review.',
            style: TextStyle(color: VN.muted, fontSize: 13)),
      ],
    ];
  }

  List<Widget> _progress() {
    final comparison = _upload?['comparison'] as Json?;
    final jobStatus = _job?['status'] as String?;
    final steps = [
      ('Photo uploaded', _phase.index > _Phase.uploading.index),
      (
        _phase == _Phase.done
            ? 'AI analysis done'
            : (jobStatus == 'running' ? 'AI is analysing…' : 'Waiting for the AI worker…'),
        _phase == _Phase.done
      ),
    ];
    return [
      SectionCard(
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          for (final (label, done) in steps)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(children: [
                done
                    ? Icon(Icons.check_circle, color: VN.ok)
                    : (_phase == _Phase.failed
                        ? Icon(Icons.cancel, color: VN.badFg)
                        : const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))),
                const SizedBox(width: 10),
                Expanded(child: Text(label, style: const TextStyle(fontSize: 16))),
              ]),
            ),
          if (_phase == _Phase.uploading) const Padding(padding: EdgeInsets.only(top: 4), child: Text('Uploading the photo…')),
          if (_showWorkerHint && _phase == _Phase.waiting) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: VN.warnBg, borderRadius: BorderRadius.circular(VN.r1)),
              child: Text(
                'Still waiting. If the AI worker is not running, start it on the laptop: '
                'cd backend; flask ai-worker. Loading the AI models takes 2–3 minutes.',
                style: TextStyle(color: VN.warnFg),
              ),
            ),
          ],
        ]),
      ),
      if (_error != null) ...[const SizedBox(height: 12), ErrorBox(_error!)],
      if (_phase == _Phase.done && _result != null && comparison != null) ...[
        const SizedBox(height: 12),
        CompareView(
          api: api,
          previousPath: (_result!['aligned_previous_url'] as String?) ?? '/api/images/${(comparison['previous_image'] as Json)['id']}/file',
          currentPath: '/api/images/${(comparison['current_image'] as Json)['id']}/file',
          heatmapPath: _result!['heatmap_url'] as String?,
        ),
        const SizedBox(height: 12),
        SectionCard(child: AnalysisSummary(result: _result!)),
      ],
      if (comparison != null && _phase != _Phase.uploading) ...[
        const SizedBox(height: 12),
        AuthenticityCard(
            api: api, imageId: (comparison['previous_image'] as Json)['id'] as int, title: 'Previous photo (from the database): genuine?', pollEvery: widget.pollEvery),
        const SizedBox(height: 12),
        AuthenticityCard(
            api: api, imageId: (comparison['current_image'] as Json)['id'] as int, title: 'Current photo: genuine?', pollEvery: widget.pollEvery),
      ],
      const SizedBox(height: 16),
      if (_phase == _Phase.done && comparison != null)
        FilledButton.icon(
          onPressed: () => Navigator.of(context).push(MaterialPageRoute(
              builder: (_) => PhotoReviewScreen(
                  session: widget.session, imageId: (comparison['current_image'] as Json)['id'] as int, title: 'Photo review'))),
          icon: const Icon(Icons.fact_check_outlined),
          label: const Text('Go to review'),
        ),
      if (_phase == _Phase.done || _phase == _Phase.failed) ...[
        const SizedBox(height: 10),
        OutlinedButton(onPressed: _reset, child: const Text('Verify another photo')),
      ],
      const SizedBox(height: 24),
    ];
  }
}

/// The "previous" side: the area's latest approved photo from the database (it cannot be uploaded here).
class _ReferenceSlot extends StatelessWidget {
  const _ReferenceSlot({required this.api, required this.areaChosen, required this.baseline, required this.error});

  final VastuApi api;
  final bool areaChosen;
  final Json? baseline;
  final String? error;

  @override
  Widget build(BuildContext context) {
    final image = baseline?['image'] as Json?;
    final thumb = image?['thumbnail_url'] as String?;
    Widget body;
    if (!areaChosen) {
      body = Text('Choose an area to see the photo it is compared with.', style: TextStyle(color: VN.muted, fontSize: 13));
    } else if (error != null) {
      body = Text(error!, style: TextStyle(color: VN.badFg, fontSize: 13));
    } else if (baseline == null) {
      body = const Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5)));
    } else if (image == null) {
      body = const Text('No approved photo for this area yet. Upload one and approve it in Review first.',
          style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600));
    } else {
      final date = DateTime.tryParse(image['uploaded_at'] as String? ?? '');
      body = Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (thumb != null)
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(VN.r1),
              child: AuthImage(api, thumb, semanticLabel: 'Latest approved photo of this area'),
            ),
          ),
        const SizedBox(height: 6),
        Text('${image['stage_label']}${date == null ? '' : ' · ${date.day}/${date.month}/${date.year}'}',
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
      ]);
    }
    return Semantics(
      label: 'Previous image from the database',
      child: Container(
        height: 150,
        padding: const EdgeInsets.all(8),
        decoration: BoxDecoration(
          color: VN.panel,
          borderRadius: BorderRadius.circular(VN.r2),
          border: Border.all(color: VN.ruleStrong),
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text('Previous · from database', style: TextStyle(color: VN.muted, fontSize: 12, fontWeight: FontWeight.w600)),
          const SizedBox(height: 6),
          Expanded(child: body),
        ]),
      ),
    );
  }
}

class _PhotoSlot extends StatelessWidget {
  const _PhotoSlot({required this.label, required this.file, required this.picker, required this.onPicked});

  final String label;
  final UploadFile? file;
  final PhotoPicker picker;
  final ValueChanged<UploadFile> onPicked;

  /// Camera only: AI verification checks a photo taken on site now, never one from the gallery.
  Future<void> _choose(BuildContext context) async {
    final picked = await picker(camera: true);
    if (picked != null) onPicked(picked);
  }

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: file == null ? 'Add $label' : 'Change $label',
      child: InkWell(
        onTap: () => _choose(context),
        borderRadius: BorderRadius.circular(VN.r2),
        child: Container(
          height: 150,
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(
            color: VN.panel,
            borderRadius: BorderRadius.circular(VN.r2),
            border: Border.all(color: file == null ? VN.ruleStrong : VN.primary, width: 1.5),
          ),
          child: file == null
              ? Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                  Icon(Icons.add_a_photo_outlined, size: 34, color: VN.muted),
                  const SizedBox(height: 8),
                  Text(label, style: const TextStyle(fontWeight: FontWeight.w600)),
                  Text('Tap to open the camera', style: TextStyle(color: VN.muted, fontSize: 13)),
                ])
              : Stack(fit: StackFit.expand, children: [
                  Image.memory(file!.bytes, fit: BoxFit.cover),
                  Positioned(
                    left: 8,
                    bottom: 8,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(color: VN.night.withValues(alpha: 0.85), borderRadius: BorderRadius.circular(VN.r1)),
                      child: Text(label, style: const TextStyle(color: Colors.white, fontSize: 12)),
                    ),
                  ),
                ]),
        ),
      ),
    );
  }
}
