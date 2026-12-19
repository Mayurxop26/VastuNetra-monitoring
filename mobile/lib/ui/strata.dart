import 'package:material_ui/material_ui.dart';

import 'theme.dart';

/// The VastuNetra mark: the eight stage layers stacked, finishing on top.
class StrataMark extends StatelessWidget {
  const StrataMark({super.key, this.size = 28});

  final double size;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size,
      child: Column(children: [
        for (final s in VN.stageOrder.reversed)
          Expanded(child: Container(margin: const EdgeInsets.only(bottom: 0.6), color: VN.stage(s))),
      ]),
    );
  }
}

/// A coloured square plus words: how status is shown everywhere (not a filled pill).
class StatusMark extends StatelessWidget {
  const StatusMark(this.text, {super.key, required this.colour, this.size = 13, this.bold = true});

  final String text;
  final Color colour;
  final double size;
  final bool bold;

  @override
  Widget build(BuildContext context) {
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Container(width: size * 0.62, height: size * 0.62, color: colour),
      SizedBox(width: size * 0.45),
      Flexible(
        child: Text(text,
            style: TextStyle(color: colour, fontSize: size, fontWeight: bold ? FontWeight.w600 : FontWeight.w500)),
      ),
    ]);
  }
}

/// An area's eight stages as one bar: each segment sized by weight and coloured by its material.
/// Verified and completed are solid, in progress is half filled, not started is an empty outline.
class StageStrata extends StatelessWidget {
  const StageStrata({super.key, required this.stages, this.height = 12, this.showCaption = true});

  final List<Map<String, dynamic>> stages;
  final double height;
  final bool showCaption;

  static const _statusWords = {
    'not_started': 'not started', 'in_progress': 'in progress', 'completed': 'completed', 'verified': 'verified',
  };

  @override
  Widget build(BuildContext context) {
    if (stages.isEmpty) return const SizedBox.shrink();
    final current = stages.firstWhere((s) => s['status'] == 'in_progress',
        orElse: () => stages.firstWhere((s) => s['status'] == 'not_started', orElse: () => const {}));
    final summary = stages.map((s) => '${s['label'] ?? s['stage']}: ${_statusWords[s['status']] ?? s['status']}').join(', ');
    return Semantics(
      label: 'Stages. $summary',
      child: ExcludeSemantics(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SizedBox(
            height: height,
            child: Row(children: [
              for (final s in stages)
                Expanded(
                  flex: ((s['weight_percent'] as num?) ?? 12).round().clamp(1, 100),
                  child: Padding(padding: const EdgeInsets.only(right: 2), child: _Segment(s)),
                ),
            ]),
          ),
          if (showCaption) ...[
            const SizedBox(height: 6),
            current.isEmpty
                ? const Text('All stages done', style: TextStyle(fontSize: 13, color: VN.muted))
                : Row(children: [
                    Container(width: 9, height: 9, color: VN.stage(current['stage'] as String?)),
                    const SizedBox(width: 6),
                    Text('${current['label'] ?? current['stage']}',
                        style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                    Text('  ${_statusWords[current['status']] ?? ''}', style: const TextStyle(fontSize: 13, color: VN.muted)),
                  ]),
          ],
        ]),
      ),
    );
  }
}

class _Segment extends StatelessWidget {
  const _Segment(this.s);

  final Map<String, dynamic> s;

  @override
  Widget build(BuildContext context) {
    final c = VN.stage(s['stage'] as String?);
    switch (s['status']) {
      case 'verified':
      case 'completed':
        return Container(color: c);
      case 'in_progress':
        return Container(
          decoration: BoxDecoration(border: Border.all(color: c, width: 1.2)),
          child: FractionallySizedBox(alignment: Alignment.centerLeft, widthFactor: 0.5, child: Container(color: c)),
        );
      default:
        return Container(decoration: BoxDecoration(color: VN.panel, border: Border.all(color: VN.line)));
    }
  }
}

/// Verified (solid), reported by the site team (hatched) and the AI estimate (blue marker) on one line.
/// Values are percentages; null means "no data yet" and is shown as a dash, never as 0.
class LevelLine extends StatelessWidget {
  const LevelLine({super.key, this.verified, this.reported, this.ai, this.aiNeedsReview = false, this.height = 12});

  final double? verified;
  final double? reported;
  final double? ai;
  final bool aiNeedsReview;
  final double height;

  static String pctText(double? v) => v == null ? '–' : '${v % 1 == 0 ? v.toStringAsFixed(0) : v.toStringAsFixed(1)}%';

  @override
  Widget build(BuildContext context) {
    final parts = ['Verified ${pctText(verified)}', 'reported ${pctText(reported)}', if (ai != null) 'AI estimate ${pctText(ai)}'];
    return Semantics(
      label: parts.join(', '),
      child: ExcludeSemantics(
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          SizedBox(
            height: height + 14,
            child: CustomPaint(
              painter: _LevelPainter(verified: verified, reported: reported, ai: ai, dashed: aiNeedsReview, barHeight: height),
            ),
          ),
          const SizedBox(height: 4),
          Wrap(spacing: 16, runSpacing: 4, children: [
            _Reading('Verified', verified, const _Key.solid()),
            _Reading('Reported', reported, const _Key.hatched()),
            if (ai != null) _Reading('AI estimate', ai, const _Key.ai()),
          ]),
        ]),
      ),
    );
  }
}

class _Reading extends StatelessWidget {
  const _Reading(this.label, this.value, this.keyMark);

  final String label;
  final double? value;
  final Widget keyMark;

  @override
  Widget build(BuildContext context) {
    return Row(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.center, children: [
      keyMark,
      const SizedBox(width: 5),
      Text(label, style: const TextStyle(fontSize: 13, color: VN.muted)),
      const SizedBox(width: 5),
      Text(LevelLine.pctText(value), style: VN.figure(15)),
    ]);
  }
}

class _Key extends StatelessWidget {
  const _Key.solid() : kind = 0;
  const _Key.hatched() : kind = 1;
  const _Key.ai() : kind = 2;

  final int kind;

  @override
  Widget build(BuildContext context) {
    if (kind == 2) {
      return Transform.rotate(angle: 0.785, child: Container(width: 8, height: 8, color: VN.chalk));
    }
    return SizedBox(width: 10, height: 10, child: CustomPaint(painter: _KeyPainter(hatched: kind == 1)));
  }
}

class _KeyPainter extends CustomPainter {
  _KeyPainter({required this.hatched});

  final bool hatched;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    if (!hatched) {
      canvas.drawRect(rect, Paint()..color = VN.ink);
      return;
    }
    canvas.drawRect(rect, Paint()..color = VN.ink2..style = PaintingStyle.stroke..strokeWidth = 1);
    _hatch(canvas, rect, VN.ink2);
  }

  @override
  bool shouldRepaint(_KeyPainter old) => old.hatched != hatched;
}

void _hatch(Canvas canvas, Rect r, Color c) {
  final p = Paint()
    ..color = c.withValues(alpha: 0.7)
    ..strokeWidth = 1.2;
  canvas.save();
  canvas.clipRect(r);
  for (double x = r.left - r.height; x < r.right; x += 4.5) {
    canvas.drawLine(Offset(x, r.bottom), Offset(x + r.height, r.top), p);
  }
  canvas.restore();
}

class _LevelPainter extends CustomPainter {
  _LevelPainter({this.verified, this.reported, this.ai, required this.dashed, required this.barHeight});

  final double? verified;
  final double? reported;
  final double? ai;
  final bool dashed;
  final double barHeight;

  double _x(double v, Size s) => s.width * (v.clamp(0, 100) / 100);

  @override
  void paint(Canvas canvas, Size size) {
    const top = 9.0;
    final track = Rect.fromLTWH(0, top, size.width, barHeight);
    canvas.drawRect(track, Paint()..color = VN.rail);
    if (reported != null) _hatch(canvas, Rect.fromLTWH(0, top, _x(reported!, size), barHeight), VN.ink2);
    if (verified != null) canvas.drawRect(Rect.fromLTWH(0, top, _x(verified!, size), barHeight), Paint()..color = VN.ink);
    if (ai != null) {
      final x = _x(ai!, size);
      final p = Paint()
        ..color = VN.chalk
        ..strokeWidth = 2.5;
      if (dashed) {
        for (double y = top - 4; y < top + barHeight + 4; y += 4) {
          canvas.drawLine(Offset(x, y), Offset(x, y + 2), p);
        }
      } else {
        canvas.drawLine(Offset(x, top - 4), Offset(x, top + barHeight + 4), p);
      }
      final d = Path()
        ..moveTo(x, top - 9)
        ..lineTo(x + 4, top - 5)
        ..lineTo(x, top - 1)
        ..lineTo(x - 4, top - 5)
        ..close();
      canvas.drawPath(d, Paint()..color = VN.chalk);
    }
  }

  @override
  bool shouldRepaint(_LevelPainter o) =>
      o.verified != verified || o.reported != reported || o.ai != ai || o.dashed != dashed;
}
