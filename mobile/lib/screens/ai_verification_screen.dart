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

/// Previous + current photo → normal upload → the real AI result on the same screen
/// (same flow as the website's AI Verification page; no special endpoint, nothing simulated).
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
  UploadFile? _previous;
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
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  String? get _missing {
    if (_project == null) return 'Choose a project first';
    if (_areaId == null) return 'Choose the area';
    if (_stage == null) return 'Choose the stage in the photo';
    if (_previous == null) return 'Add the previous image to continue';
    if (_current == null) return 'Add the current image to continue';
    return null;
  }

  Future<void> _run() async {
    if (_missing != null) return;
    setState(() {
      _phase = _Phase.uploading;
      _error = null;
    });
    try {
      final upload = await api.upload(_areaId!, stage: _stage!, previousStage: _stage, current: _current!, previous: _previous!);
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
        _error = e.fieldError('current') ?? e.fieldError('previous') ?? e.message;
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
      _previous = null;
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
      const Text('Add a previous and a current photo of the same spot. The AI finds the stage, its confidence and what changed.',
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
          onChanged: (v) => setState(() => _areaId = v),
        ),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(
          initialValue: _stage,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Stage shown in the photos'),
          items: [for (final s in _stages) DropdownMenuItem(value: s['stage'] as String, child: Text(s['label'] as String))],
          onChanged: (v) => setState(() => _stage = v),
        ),
        const SizedBox(height: 16),
        Row(children: [
          Expanded(child: _PhotoSlot(label: 'Previous image', file: _previous, picker: widget.picker, onPicked: (f) => setState(() => _previous = f))),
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
        const Text('The photos are saved to the project like a normal upload and go through the usual review.',
            style: TextStyle(color: VN.muted, fontSize: 13)),
      ],
    ];
  }

  List<Widget> _progress() {
    final comparison = _upload?['comparison'] as Json?;
    final jobStatus = _job?['status'] as String?;
    final steps = [
      ('Photos uploaded', _phase.index > _Phase.uploading.index),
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
                    ? const Icon(Icons.check_circle, color: VN.ok)
                    : (_phase == _Phase.failed
                        ? const Icon(Icons.cancel, color: VN.badFg)
                        : const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))),
                const SizedBox(width: 10),
                Expanded(child: Text(label, style: const TextStyle(fontSize: 16))),
              ]),
            ),
          if (_phase == _Phase.uploading) const Padding(padding: EdgeInsets.only(top: 4), child: Text('Uploading the photos…')),
          if (_showWorkerHint && _phase == _Phase.waiting) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: VN.warnBg, borderRadius: BorderRadius.circular(VN.r1)),
              child: const Text(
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
            api: api, imageId: (comparison['previous_image'] as Json)['id'] as int, title: 'Previous photo: genuine?', pollEvery: widget.pollEvery),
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
        OutlinedButton(onPressed: _reset, child: const Text('Verify another pair')),
      ],
      const SizedBox(height: 24),
    ];
  }
}

class _PhotoSlot extends StatelessWidget {
  const _PhotoSlot({required this.label, required this.file, required this.picker, required this.onPicked});

  final String label;
  final UploadFile? file;
  final PhotoPicker picker;
  final ValueChanged<UploadFile> onPicked;

  Future<void> _choose(BuildContext context) async {
    final camera = await showModalBottomSheet<bool>(
      context: context,
      builder: (context) => SafeArea(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          ListTile(leading: const Icon(Icons.photo_camera_outlined), title: const Text('Take photo'), onTap: () => Navigator.pop(context, true)),
          ListTile(leading: const Icon(Icons.photo_library_outlined), title: const Text('Choose from gallery'), onTap: () => Navigator.pop(context, false)),
        ]),
      ),
    );
    if (camera == null) return;
    final picked = await picker(camera: camera);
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
            color: Colors.white,
            borderRadius: BorderRadius.circular(VN.r2),
            border: Border.all(color: file == null ? VN.ruleStrong : VN.primary, width: 1.5),
          ),
          child: file == null
              ? Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                  const Icon(Icons.add_a_photo_outlined, size: 34, color: VN.muted),
                  const SizedBox(height: 8),
                  Text(label, style: const TextStyle(fontWeight: FontWeight.w600)),
                  const Text('Tap to add', style: TextStyle(color: VN.muted, fontSize: 13)),
                ])
              : Stack(fit: StackFit.expand, children: [
                  Image.memory(file!.bytes, fit: BoxFit.cover),
                  Positioned(
                    left: 8,
                    bottom: 8,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(color: VN.ink.withValues(alpha: 0.85), borderRadius: BorderRadius.circular(VN.r1)),
                      child: Text(label, style: const TextStyle(color: Colors.white, fontSize: 12)),
                    ),
                  ),
                ]),
        ),
      ),
    );
  }
}
