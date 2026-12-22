import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/photo_location.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';
import 'photo_picker.dart';

/// One choice per screen: project → area → stage → photo → send.
/// Shown when a photo has no GPS (the server refuses it too).
const noLocationMessage = 'This photo has no location (GPS). Turn on location in your camera settings and '
    'take the photo again with Open camera.';

class TakePhotoScreen extends StatefulWidget {
  const TakePhotoScreen({super.key, required this.session, this.picker = pickPhoto});

  final Session session;
  final PhotoPicker picker;

  @override
  State<TakePhotoScreen> createState() => _TakePhotoScreenState();
}

enum _Step { project, area, stage, photo, done }

class _TakePhotoScreenState extends State<TakePhotoScreen> {
  VastuApi get api => widget.session.api;

  _Step _step = _Step.project;
  List<Json>? _projects;
  Json? _project;
  Json? _area;
  List<Json> _stages = [];
  Json? _stage;
  UploadFile? _photo;
  Json? _rules;
  Json? _result;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _start();
  }

  Future<void> _start() async {
    setState(() => _error = null);
    try {
      final results = await Future.wait([api.projects(), api.meta(), api.imageRules()]);
      _projects = (results[0] as List<Json>).where((p) => p['status'] != 'cancelled').toList();
      _stages = ((results[1] as Json)['stages'] as List).cast<Json>();
      _rules = results[2] as Json;
      if (_projects!.length == 1) {
        await _chooseProject(_projects!.first);
      } else {
        setState(() {});
      }
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    }
  }

  Future<void> _chooseProject(Json p) async {
    setState(() => _busy = true);
    try {
      _project = await api.project(p['id'] as int);
      setState(() => _step = _Step.area);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Instant check with the server's own rules; the server still checks everything.
  String? _precheck(UploadFile file) {
    final rules = _rules;
    if (rules == null) return null;
    final ext = file.name.contains('.') ? file.name.split('.').last.toLowerCase() : '';
    final allowed = (rules['allowed_extensions'] as List).cast<String>();
    if (!allowed.contains(ext)) return 'This file type is not allowed. Use ${allowed.join(', ')}.';
    final max = rules['max_bytes'] as int;
    if (file.bytes.length > max) return 'The photo is too big (max ${(max / 1048576).round()} MB).';
    if (rules['gps_required'] == true && hasGpsLocation(file.bytes) == false) return noLocationMessage;
    return null;
  }

  Future<void> _pick(bool camera) async {
    final file = await widget.picker(camera: camera);
    if (file == null) return;
    setState(() {
      _photo = file;
      _error = _precheck(file);
    });
  }

  Future<void> _send() async {
    if (_photo == null || _error != null) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      _result = await api.upload(_area!['id'] as int, stage: _stage!['stage'] as String, current: _photo!);
      setState(() => _step = _Step.done);
    } on ApiException catch (e) {
      setState(() => _error = e.fieldError('current') ?? e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _back() {
    setState(() {
      _error = null;
      switch (_step) {
        case _Step.area:
          if ((_projects?.length ?? 0) > 1) {
            _step = _Step.project;
          } else {
            Navigator.of(context).pop();
          }
        case _Step.stage:
          _step = _Step.area;
        case _Step.photo:
          _photo = null;
          _step = _Step.stage;
        case _Step.project:
        case _Step.done:
          Navigator.of(context).pop();
      }
    });
  }

  String get _title => switch (_step) {
        _Step.project => 'Which project?',
        _Step.area => 'Where are you?',
        _Step.stage => 'What work is in the photo?',
        _Step.photo => _photo == null ? 'Take the photo' : 'Looks good? Send it.',
        _Step.done => 'Photo sent',
      };

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: _step == _Step.project || _step == _Step.done,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _back();
      },
      child: Scaffold(
        appBar: AppBar(title: const Text('New photo')),
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text(_title, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
              if (_area != null && _step.index > _Step.area.index)
                Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: Text(
                    [_area!['name'], if (_stage != null && _step.index > _Step.stage.index) _stage!['label']].join(' · '),
                    style: TextStyle(color: VN.muted, fontSize: 15),
                  ),
                ),
              const SizedBox(height: 16),
              if (_error != null) ...[ErrorBox(_error!, onRetry: _projects == null ? _start : null), const SizedBox(height: 12)],
              Expanded(child: _body()),
            ]),
          ),
        ),
      ),
    );
  }

  Widget _body() {
    if (_busy && _step != _Step.photo) return const Center(child: CircularProgressIndicator());
    switch (_step) {
      case _Step.project:
        if (_projects == null) return const Center(child: CircularProgressIndicator());
        if (_projects!.isEmpty) {
          return const EmptyState(
              icon: Icons.domain_disabled_outlined,
              title: 'No project yet',
              text: 'Ask your project manager to add you to a project.');
        }
        return _choices(_projects!, (p) => p['name'] as String, _chooseProject);
      case _Step.area:
        final areas = (_project!['areas'] as List).cast<Json>();
        if (areas.isEmpty) {
          return const EmptyState(
              icon: Icons.map_outlined, title: 'No areas yet', text: 'The project has no areas. Ask your project manager.');
        }
        return _choices(areas, (a) => a['name'] as String, (a) async => setState(() {
              _area = a;
              _step = _Step.stage;
            }));
      case _Step.stage:
        return _choices(_stages, (s) => s['label'] as String, (s) async => setState(() {
              _stage = s;
              _step = _Step.photo;
            }));
      case _Step.photo:
        return _photoStep();
      case _Step.done:
        return _doneStep();
    }
  }

  Widget _choices(List<Json> items, String Function(Json) label, Future<void> Function(Json) onTap) {
    return ListView.separated(
      itemCount: items.length,
      separatorBuilder: (_, _) => const SizedBox(height: 10),
      itemBuilder: (context, i) => Material(
        color: VN.panel,
        borderRadius: BorderRadius.circular(VN.r2),
        child: InkWell(
          borderRadius: BorderRadius.circular(VN.r2),
          onTap: () => onTap(items[i]),
          child: Container(
            constraints: const BoxConstraints(minHeight: 64),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(VN.r2), border: Border.all(color: VN.ruleStrong, width: 1.5)),
            child: Row(children: [
              Container(
                width: 38,
                height: 38,
                alignment: Alignment.center,
                decoration: BoxDecoration(color: VN.warnBg, borderRadius: BorderRadius.circular(VN.r1)),
                child: Text('${i + 1}', style: TextStyle(color: VN.warnFg, fontWeight: FontWeight.w700)),
              ),
              const SizedBox(width: 14),
              Expanded(child: Text(label(items[i]), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600))),
              Icon(Icons.chevron_right, color: VN.muted),
            ]),
          ),
        ),
      ),
    );
  }

  Widget _photoStep() {
    if (_photo == null) {
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        FilledButton.icon(
          onPressed: () => _pick(true),
          icon: const Icon(Icons.photo_camera_outlined, size: 30),
          label: const Text('Open camera'),
          style: FilledButton.styleFrom(minimumSize: const Size(64, 96), textStyle: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
        ),
        const SizedBox(height: 12),
        OutlinedButton.icon(
          onPressed: () => _pick(false),
          icon: const Icon(Icons.photo_library_outlined),
          label: const Text('Choose from gallery'),
        ),
        const SizedBox(height: 16),
        Text('Stand where the last photo of this area was taken, so the AI can compare them.',
            style: TextStyle(color: VN.muted, fontSize: 15)),
        if (_rules?['gps_required'] == true) ...[
          const SizedBox(height: 8),
          Text('Turn on location in your camera settings. Photos without location are refused.',
              style: TextStyle(color: VN.muted, fontSize: 15, fontWeight: FontWeight.w600)),
        ],
      ]);
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Expanded(
        child: ClipRRect(
          borderRadius: BorderRadius.circular(VN.r2),
          child: Image.memory(_photo!.bytes, fit: BoxFit.cover, semanticLabel: 'The photo you took'),
        ),
      ),
      const SizedBox(height: 14),
      Row(children: [
        Expanded(child: OutlinedButton(onPressed: _busy ? null : () => _pick(true), child: const Text('Retake'))),
        const SizedBox(width: 12),
        Expanded(
          child: FilledButton(
            onPressed: _busy || _error != null ? null : _send,
            child: _busy
                ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                : const Text('Send photo'),
          ),
        ),
      ]),
    ]);
  }

  Widget _doneStep() {
    final r = _result!;
    final warnings = (r['warnings'] as List? ?? const []).cast<String>();
    final hasComparison = r['comparison'] != null;
    return ListView(children: [
      const SizedBox(height: 12),
      Center(
        child: Container(
          width: 96,
          height: 96,
          decoration: BoxDecoration(color: VN.okBg, shape: BoxShape.circle),
          child: Icon(Icons.check, size: 52, color: VN.okFg),
        ),
      ),
      const SizedBox(height: 16),
      Text(
        hasComparison
            ? 'The AI compares it with the last approved photo now. Your engineer will review it.'
            : 'Your engineer will review it. ${r['comparison_reason'] ?? ''}',
        textAlign: TextAlign.center,
        style: TextStyle(fontSize: 16, color: VN.muted, height: 1.4),
      ),
      if (warnings.isNotEmpty) ...[
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(color: VN.warnBg, borderRadius: BorderRadius.circular(VN.r1)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Please note', style: TextStyle(color: VN.warnFg, fontWeight: FontWeight.w700)),
            for (final w in warnings) Text('• $w', style: TextStyle(color: VN.warnFg)),
          ]),
        ),
      ],
      const SizedBox(height: 24),
      FilledButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Done')),
    ]);
  }
}
