import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import 'format.dart';
import 'theme.dart';
import 'widgets.dart';

/// Before/after slider over the AI's aligned previous photo and the current photo, with the
/// change heatmap as a second view. Everything shown comes from the AI worker's saved files.
class CompareView extends StatefulWidget {
  const CompareView({super.key, required this.api, required this.previousPath, required this.currentPath, this.heatmapPath});

  final VastuApi api;
  final String previousPath;
  final String currentPath;
  final String? heatmapPath;

  @override
  State<CompareView> createState() => _CompareViewState();
}

class _CompareViewState extends State<CompareView> {
  double _split = 0.5;
  bool _heatmap = false;

  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (widget.heatmapPath != null)
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: SegmentedButton<bool>(
            segments: const [
              ButtonSegment(value: false, label: Text('Before / after'), icon: Icon(Icons.compare)),
              ButtonSegment(value: true, label: Text('Change heatmap'), icon: Icon(Icons.blur_on)),
            ],
            selected: {_heatmap},
            onSelectionChanged: (s) => setState(() => _heatmap = s.first),
          ),
        ),
      ClipRRect(
        borderRadius: BorderRadius.circular(VN.r2),
        child: AspectRatio(
          aspectRatio: 4 / 3,
          child: _heatmap
              ? AuthImage(widget.api, widget.heatmapPath!, semanticLabel: 'Change heatmap: red areas changed most')
              : LayoutBuilder(builder: (context, c) {
                  return GestureDetector(
                    onHorizontalDragUpdate: (d) =>
                        setState(() => _split = (d.localPosition.dx / c.maxWidth).clamp(0.0, 1.0)),
                    onTapDown: (d) => setState(() => _split = (d.localPosition.dx / c.maxWidth).clamp(0.0, 1.0)),
                    child: Stack(fit: StackFit.expand, children: [
                      AuthImage(widget.api, widget.currentPath, semanticLabel: 'Current photo'),
                      ClipRect(
                        clipper: _LeftClipper(_split),
                        child: AuthImage(widget.api, widget.previousPath, semanticLabel: 'Previous photo'),
                      ),
                      Positioned(left: c.maxWidth * _split - 1.5, top: 0, bottom: 0, child: Container(width: 3, color: Colors.white)),
                      Positioned(
                        left: c.maxWidth * _split - 20,
                        top: c.maxHeight / 2 - 20,
                        child: Container(
                          width: 40,
                          height: 40,
                          decoration: const BoxDecoration(color: Colors.white, shape: BoxShape.circle),
                          child: const Icon(Icons.swap_horiz, color: VN.ink),
                        ),
                      ),
                      const Positioned(left: 10, top: 10, child: _Tag('Previous')),
                      const Positioned(right: 10, top: 10, child: _Tag('Current')),
                    ]),
                  );
                }),
        ),
      ),
      if (!_heatmap)
        const Padding(
          padding: EdgeInsets.only(top: 6),
          child: Text('Drag across the photo to compare.', style: TextStyle(color: VN.muted, fontSize: 13)),
        ),
    ]);
  }
}

class _LeftClipper extends CustomClipper<Rect> {
  _LeftClipper(this.fraction);

  final double fraction;

  @override
  Rect getClip(Size size) => Rect.fromLTWH(0, 0, size.width * fraction, size.height);

  @override
  bool shouldReclip(_LeftClipper old) => old.fraction != fraction;
}

class _Tag extends StatelessWidget {
  const _Tag(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(color: VN.ink.withValues(alpha: 0.85), borderRadius: BorderRadius.circular(VN.r1)),
        child: Text(text, style: const TextStyle(color: Colors.white, fontSize: 12)),
      );
}

/// The AI's stage, confidence and progress estimate for one comparison result.
class AnalysisSummary extends StatelessWidget {
  const AnalysisSummary({super.key, required this.result});

  final Json result;

  @override
  Widget build(BuildContext context) {
    final confidence = (result['confidence'] as num?)?.toDouble() ?? 0;
    final threshold = (result['confidence_threshold'] as num?)?.toDouble() ?? 0.6;
    final needsReview = result['needs_manual_review'] == true;
    final progress = result['progress_estimate'];
    final notes = ((result['change_summary'] as Json?)?['notes'] as List? ?? const []).cast<String>();
    final warnings = (result['warnings'] as List? ?? const []).cast<dynamic>().map((w) => w is Map ? w['message'] ?? '$w' : '$w');
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const Row(children: [Pill('AI suggestion', tone: Tone.info, icon: Icons.auto_awesome)]),
      const SizedBox(height: 8),
      Row(children: [
        if (result['detected_stage'] != null) ...[
          Container(width: 14, height: 14, color: VN.stage(result['detected_stage'] as String?)),
          const SizedBox(width: 8),
        ],
        Expanded(
          child: Text(result['detected_stage_label'] as String? ?? 'No stage recognised',
              style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w700, height: 1.1)),
        ),
      ]),
      if (result['previous_detected_stage_label'] != null)
        Text('Previous photo: ${result['previous_detected_stage_label']}', style: const TextStyle(color: VN.muted)),
      const SizedBox(height: 14),
      ConfidenceMeter(confidence: confidence, threshold: threshold, needsReview: needsReview),
      const SizedBox(height: 14),
      Row(children: [
        Expanded(child: _Figure('AI progress for this area', progress == null ? '–' : '${(progress as num).toStringAsFixed(1)}%')),
        const SizedBox(width: 10),
        Expanded(child: _Figure('Photo changed', pct((result['change_summary'] as Json?)?['changed_fraction'] as num?))),
      ]),
      if (notes.isNotEmpty || warnings.isNotEmpty) ...[
        const SizedBox(height: 12),
        for (final n in [...warnings, ...notes].take(4))
          Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: Text('• $n', style: const TextStyle(color: VN.muted, fontSize: 13)),
          ),
      ],
    ]);
  }
}

class _Figure extends StatelessWidget {
  const _Figure(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(12),
        decoration: const BoxDecoration(border: Border(left: BorderSide(color: VN.ink, width: 2))),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(label, style: const TextStyle(color: VN.muted, fontSize: 13)),
          const SizedBox(height: 2),
          Text(value, style: VN.figure(26)),
        ]),
      );
}

/// Authenticity verdict of one photo with the checks that fired. Polls while the check is running.
class AuthenticityCard extends StatefulWidget {
  const AuthenticityCard({super.key, required this.api, required this.imageId, required this.title,
      this.pollEvery = const Duration(seconds: 3), this.onReviewed});

  final VastuApi api;
  final int imageId;
  final String title;
  final Duration pollEvery;

  /// Called after a PM/Admin cleared or rejected the photo here.
  final VoidCallback? onReviewed;

  @override
  State<AuthenticityCard> createState() => _AuthenticityCardState();
}

class _AuthenticityCardState extends State<AuthenticityCard> {
  Json? _data;
  String? _error;
  Timer? _timer;
  bool _busy = false;
  final _note = TextEditingController();

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _timer?.cancel();
    _note.dispose();
    super.dispose();
  }

  Future<void> _decide(Json report, bool approve) async {
    if (!approve && _note.text.trim().length < 3) {
      setState(() => _error = 'Write why the photo is rejected (at least 3 characters).');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.reviewAuthenticity(report['id'] as int, approve: approve, note: _note.text);
      await _load();
      widget.onReviewed?.call();
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.fieldError('note') ?? e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _load() async {
    try {
      final data = await widget.api.authenticity(widget.imageId);
      if (!mounted) return;
      setState(() {
        _data = data;
        _error = null;
      });
      final status = (data['job'] as Json?)?['status'];
      if (status == 'queued' || status == 'running') _timer = Timer(widget.pollEvery, _load);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final report = _data?['report'] as Json?;
    final status = (_data?['job'] as Json?)?['status'];
    Widget body;
    if (_error != null && _data == null) {
      body = ErrorBox(_error!, onRetry: _load);
    } else if (_data == null || (report == null && (status == 'queued' || status == 'running'))) {
      body = const Row(children: [
        SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)),
        SizedBox(width: 10),
        Text('Checking the photo…'),
      ]);
    } else if (report == null) {
      body = Text(status == 'failed' ? 'The check failed. Ask a PM to run it again.' : 'Not checked yet.',
          style: const TextStyle(color: VN.muted));
    } else {
      final fired = (report['signals'] as List? ?? const [])
          .cast<Json>()
          .where((s) => s['status'] == 'triggered')
          .toList();
      body = Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Wrap(spacing: 8, runSpacing: 6, crossAxisAlignment: WrapCrossAlignment.center, children: [
          Pill(report['verdict_label'] as String? ?? '–', tone: verdictTone(report['verdict'] as String?), icon: Icons.verified_user_outlined),
          if (report['score'] != null) Text('score ${pct(report['score'] as num)}', style: const TextStyle(color: VN.muted, fontSize: 13)),
        ]),
        if (report['needs_review'] == true) ...[
          const SizedBox(height: 6),
          Text(report['message'] as String? ?? lowConfidenceMessage, style: const TextStyle(color: VN.warnFg, fontWeight: FontWeight.w600)),
        ],
        if (fired.isEmpty)
          const Padding(padding: EdgeInsets.only(top: 8), child: Text('No warning signs found.', style: TextStyle(color: VN.okFg))),
        for (final s in fired)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Icon(Icons.warning_amber_rounded, size: 18, color: VN.warnFg),
              const SizedBox(width: 8),
              Expanded(
                child: Text.rich(TextSpan(children: [
                  TextSpan(text: '${s['label']}: ', style: const TextStyle(fontWeight: FontWeight.w600)),
                  TextSpan(text: '${s['explanation']}'),
                ]), style: const TextStyle(fontSize: 14)),
              ),
            ]),
          ),
        if (report['review_status'] == 'pending' && (_data?['permissions'] as Json?)?['can_review'] == true) ...[
          const Divider(height: 28),
          const Text('Your decision (Admin / PM)', style: TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          TextField(
            controller: _note,
            maxLength: 500,
            decoration: const InputDecoration(labelText: 'Note (needed to reject)', counterText: ''),
          ),
          if (_error != null) ...[const SizedBox(height: 8), ErrorBox(_error!)],
          const SizedBox(height: 10),
          Row(children: [
            Expanded(
              child: OutlinedButton(
                onPressed: _busy ? null : () => _decide(report, false),
                style: OutlinedButton.styleFrom(foregroundColor: VN.badFg),
                child: const Text('Reject photo'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: FilledButton(
                onPressed: _busy ? null : () => _decide(report, true),
                child: const Text('Photo is genuine'),
              ),
            ),
          ]),
        ] else if (report['review_status'] == 'pending')
          const Padding(
            padding: EdgeInsets.only(top: 10),
            child: Text('Waiting for an Admin or Project Manager to check this photo.', style: TextStyle(color: VN.muted)),
          )
        else if (report['review_decision'] != null)
          Padding(
            padding: const EdgeInsets.only(top: 10),
            child: Text(
              report['review_decision'] == 'approved'
                  ? 'Checked by a person: genuine.'
                  : 'Rejected by a person: ${report['review_note'] ?? ''}',
              style: TextStyle(color: report['review_decision'] == 'approved' ? VN.okFg : VN.badFg),
            ),
          ),
      ]);
    }
    return SectionCard(title: widget.title, child: body);
  }
}
