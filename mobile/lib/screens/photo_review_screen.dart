import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/ai_widgets.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';

const stageStatusLabels = {
  'not_started': 'Not started',
  'in_progress': 'In progress',
  'completed': 'Completed',
  'verified': 'Verified',
};

/// Site review of one photo: before/after, the AI suggestion, authenticity, and a person's decision.
/// The AI never changes a stage itself; a stage change happens only if the reviewer ticks it.
class PhotoReviewScreen extends StatefulWidget {
  const PhotoReviewScreen({super.key, required this.session, required this.imageId, this.title, this.pollEvery});

  final Session session;
  final int imageId;
  final String? title;
  final Duration? pollEvery;

  @override
  State<PhotoReviewScreen> createState() => _PhotoReviewScreenState();
}

class _PhotoReviewScreenState extends State<PhotoReviewScreen> {
  VastuApi get api => widget.session.api;

  Json? _wf;
  Json? _result;
  String? _imagePath;
  String? _error;
  String? _formError;
  bool _busy = false;
  bool _updateStage = false;
  String? _stage;
  String? _status;
  final _note = TextEditingController();

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final wf = await api.workflow(widget.imageId);
      final ai = (wf['workflow'] as Json)['ai'] as Json?;
      Json? result;
      if (ai?['comparison_id'] != null && ai?['state'] == 'done') {
        result = (await api.analysis(ai!['comparison_id'] as int))['result'] as Json?;
      }
      final suggestion = wf['ai_suggestion'] as Json?;
      if (!mounted) return;
      setState(() {
        _wf = wf;
        _result = result;
        _imagePath = '/api/images/${widget.imageId}/file';
        _error = null;
        // Pre-fill (not apply) the stage change from the AI suggestion; the reviewer decides.
        if (_stage == null && suggestion?['available'] == true) {
          _stage = suggestion!['stage'] as String?;
          _status = suggestion['suggested_status'] as String?;
        }
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _decide(bool approve) async {
    if (!approve && _note.text.trim().isEmpty) {
      setState(() => _formError = 'Write why the photo is rejected, so the worker knows what to retake.');
      return;
    }
    if (approve && _updateStage && (_stage == null || _status == null)) {
      setState(() => _formError = 'Choose the stage and its new status, or untick "Also update the stage".');
      return;
    }
    setState(() {
      _busy = true;
      _formError = null;
    });
    try {
      await api.review(widget.imageId,
          approve: approve,
          note: _note.text,
          stageUpdate: approve && _updateStage ? {'stage': _stage, 'status': _status} : null);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(approve ? 'Photo approved.' : 'Photo rejected.')));
      Navigator.of(context).pop(true);
    } on ApiException catch (e) {
      if (mounted) setState(() => _formError = e.fieldError('note') ?? e.fieldError('stage_update') ?? e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.title ?? 'Photo review')),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          if (_error != null) ErrorBox(_error!, onRetry: _load),
          if (_wf == null && _error == null) const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator())),
          if (_wf != null) ..._content(),
        ]),
      ),
    );
  }

  List<Widget> _content() {
    final workflow = _wf!['workflow'] as Json;
    final ai = workflow['ai'] as Json?;
    final result = _result;
    return [
      _Steps(steps: (workflow['steps'] as List? ?? const []).cast<Json>()),
      const SizedBox(height: 12),
      if (result != null && result['aligned_previous_url'] != null)
        CompareView(
          api: api,
          previousPath: result['aligned_previous_url'] as String,
          currentPath: _imagePath!,
          heatmapPath: result['heatmap_url'] as String?,
        )
      else
        ClipRRect(
          borderRadius: BorderRadius.circular(16),
          child: AspectRatio(aspectRatio: 4 / 3, child: AuthImage(api, _imagePath!, semanticLabel: 'Site photo')),
        ),
      const SizedBox(height: 12),
      SectionCard(
        child: result != null
            ? AnalysisSummary(result: result)
            : Text(
                ai?['state'] == 'queued' || ai?['state'] == 'running'
                    ? 'The AI is still analysing this photo. Pull down to refresh.'
                    : (ai?['reason'] as String? ?? 'No AI analysis for this photo.'),
                style: const TextStyle(color: VN.muted)),
      ),
      const SizedBox(height: 12),
      AuthenticityCard(api: api, imageId: widget.imageId, title: 'Is the photo genuine?', pollEvery: widget.pollEvery ?? const Duration(seconds: 3), onReviewed: _load),
      const SizedBox(height: 12),
      _decision(workflow),
      const SizedBox(height: 24),
    ];
  }

  Widget _decision(Json workflow) {
    final canApprove = workflow['can_approve'] == true;
    final canReview = (_wf!['permissions'] as Json?)?['can_review'] == true;
    if (!canReview || !canApprove) {
      return SectionCard(
        title: 'Decision',
        child: Text(workflow['label'] as String? ?? 'Nothing to decide yet.', style: const TextStyle(color: VN.muted)),
      );
    }
    final stages = (_wf!['stages'] as List? ?? const []).cast<Json>();
    final canVerify = (_wf!['permissions'] as Json?)?['can_verify_stages'] == true;
    final statuses = stageStatusLabels.keys.where((s) => s != 'verified' || canVerify).toList();
    final suggestion = _wf!['ai_suggestion'] as Json?;
    return SectionCard(
      title: 'Your decision',
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (suggestion?['available'] == true && suggestion?['explanation'] != null)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Text(suggestion!['explanation'] as String, style: const TextStyle(color: VN.muted)),
          ),
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          value: _updateStage,
          onChanged: (v) => setState(() => _updateStage = v ?? false),
          title: const Text('Also update the stage'),
          subtitle: const Text('Pre-filled from the AI suggestion; change it if it is wrong.'),
        ),
        if (_updateStage) ...[
          DropdownButtonFormField<String>(
            initialValue: stages.any((s) => s['stage'] == _stage) ? _stage : null,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Stage'),
            items: [
              for (final s in stages)
                DropdownMenuItem(
                    value: s['stage'] as String,
                    child: Text('${s['label']} (now ${stageStatusLabels[s['status']] ?? s['status']})')),
            ],
            onChanged: (v) => setState(() => _stage = v),
          ),
          const SizedBox(height: 10),
          DropdownButtonFormField<String>(
            initialValue: statuses.contains(_status) ? _status : null,
            decoration: const InputDecoration(labelText: 'New status'),
            items: [for (final s in statuses) DropdownMenuItem(value: s, child: Text(stageStatusLabels[s]!))],
            onChanged: (v) => setState(() => _status = v),
          ),
          const SizedBox(height: 10),
        ],
        TextField(
          controller: _note,
          maxLength: 500,
          maxLines: 2,
          decoration: const InputDecoration(labelText: 'Note (needed to reject)', counterText: ''),
        ),
        if (_formError != null) ...[const SizedBox(height: 10), ErrorBox(_formError!)],
        const SizedBox(height: 12),
        Row(children: [
          Expanded(
            child: OutlinedButton.icon(
              onPressed: _busy ? null : () => _decide(false),
              style: OutlinedButton.styleFrom(foregroundColor: VN.badFg),
              icon: const Icon(Icons.close),
              label: const Text('Reject'),
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: FilledButton.icon(
              onPressed: _busy ? null : () => _decide(true),
              style: FilledButton.styleFrom(backgroundColor: VN.ok, foregroundColor: Colors.white),
              icon: const Icon(Icons.check),
              label: const Text('Approve'),
            ),
          ),
        ]),
      ]),
    );
  }
}

class _Steps extends StatelessWidget {
  const _Steps({required this.steps});

  final List<Json> steps;

  @override
  Widget build(BuildContext context) {
    return Wrap(spacing: 6, runSpacing: 6, children: [
      for (final s in steps)
        Pill(
          '${s['label']}${s['state_label'] != null ? ': ${s['state_label']}' : ''}',
          tone: switch (s['state']) {
            'done' => Tone.ok,
            'review_pending' || 'waiting' => Tone.warn,
            'failed' || 'rejected' => Tone.bad,
            'queued' || 'running' => Tone.info,
            _ => Tone.neutral,
          },
        ),
    ]);
  }
}
