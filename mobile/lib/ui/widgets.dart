import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import 'format.dart';
import 'theme.dart';

/// Shown on every AI result whose confidence is low (project rule).
const lowConfidenceMessage = 'Requires manual verification';

enum Tone { ok, warn, bad, info, neutral }

(Color, Color) toneColors(Tone tone) => switch (tone) {
      Tone.ok => (VN.okBg, VN.okFg),
      Tone.warn => (VN.warnBg, VN.warnFg),
      Tone.bad => (VN.badBg, VN.badFg),
      Tone.info => (VN.infoBg, VN.infoFg),
      Tone.neutral => (VN.rail, VN.ink2),
    };

class Pill extends StatelessWidget {
  const Pill(this.text, {super.key, this.tone = Tone.neutral, this.icon});

  final String text;
  final Tone tone;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    // Strata style: a coloured square and words, no filled bubble.
    final (_, fg) = toneColors(tone);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        icon != null ? Icon(icon, size: 15, color: fg) : Container(width: 8, height: 8, color: fg),
        const SizedBox(width: 6),
        Flexible(child: Text(text, style: TextStyle(color: fg, fontSize: 13, fontWeight: FontWeight.w600))),
      ]),
    );
  }
}

/// Verdict of the authenticity check as a coloured pill.
Tone verdictTone(String? verdict) => switch (verdict) {
      'authentic' => Tone.ok,
      'suspicious' || 'inconclusive' => Tone.warn,
      'likely_manipulated' => Tone.bad,
      _ => Tone.neutral,
    };

class SectionCard extends StatelessWidget {
  const SectionCard({super.key, this.title, this.trailing, required this.child, this.padding = 16});

  final String? title;
  final Widget? trailing;
  final Widget child;
  final double padding;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: EdgeInsets.all(padding),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (title != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Row(children: [
                Expanded(child: Text(title!, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700, height: 1.2))),
                ?trailing,
              ]),
            ),
          child,
        ]),
      ),
    );
  }
}

/// AI confidence with the threshold marked, and the manual-verification message when it is low.
class ConfidenceMeter extends StatelessWidget {
  const ConfidenceMeter({super.key, required this.confidence, required this.threshold, required this.needsReview});

  final double confidence;
  final double threshold;
  final bool needsReview;

  @override
  Widget build(BuildContext context) {
    final colour = needsReview ? VN.warnFg : VN.ink;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Row(children: [
        const Text('Confidence', style: TextStyle(fontSize: 15)),
        const Spacer(),
        Text(pct(confidence), style: VN.figure(26, colour: colour)),
      ]),
      const SizedBox(height: 6),
      LayoutBuilder(builder: (context, c) {
        return Stack(clipBehavior: Clip.none, children: [
          Container(height: 10, decoration: BoxDecoration(color: VN.rail, borderRadius: BorderRadius.circular(1))),
          Container(
              height: 10,
              width: c.maxWidth * confidence.clamp(0, 1),
              decoration: BoxDecoration(color: colour, borderRadius: BorderRadius.circular(1))),
          Positioned(left: c.maxWidth * threshold - 1, top: -4, child: Container(width: 2, height: 18, color: VN.ink)),
        ]);
      }),
      const SizedBox(height: 4),
      Text('Manual check below ${pct(threshold)}', style: const TextStyle(fontSize: 12, color: VN.muted)),
      if (needsReview) ...[
        const SizedBox(height: 8),
        const Pill(lowConfidenceMessage, tone: Tone.warn, icon: Icons.visibility_outlined),
      ],
    ]);
  }
}

class ErrorBox extends StatelessWidget {
  const ErrorBox(this.message, {super.key, this.onRetry});

  final String message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: VN.badBg, borderRadius: BorderRadius.circular(VN.r1)),
      child: Row(children: [
        const Icon(Icons.error_outline, color: VN.badFg),
        const SizedBox(width: 10),
        Expanded(child: Text(message, style: const TextStyle(color: VN.badFg, fontSize: 14))),
        if (onRetry != null) TextButton(onPressed: onRetry, child: const Text('Try again')),
      ]),
    );
  }
}

class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.icon, required this.title, required this.text});

  final IconData icon;
  final String title;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 40, horizontal: 24),
      child: Column(children: [
        Icon(icon, size: 48, color: VN.muted),
        const SizedBox(height: 12),
        Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700), textAlign: TextAlign.center),
        const SizedBox(height: 6),
        Text(text, style: const TextStyle(color: VN.muted, fontSize: 15), textAlign: TextAlign.center),
      ]),
    );
  }
}

/// Loads a protected image (needs the auth header) and shows it. Cached per path while the app runs.
class AuthImage extends StatefulWidget {
  const AuthImage(this.api, this.path, {super.key, this.fit = BoxFit.cover, this.semanticLabel});

  final VastuApi api;
  final String path;
  final BoxFit fit;
  final String? semanticLabel;

  static final Map<String, Uint8List> _cache = {};

  @override
  State<AuthImage> createState() => _AuthImageState();
}

class _AuthImageState extends State<AuthImage> {
  Uint8List? _bytes;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(AuthImage old) {
    super.didUpdateWidget(old);
    if (old.path != widget.path) _load();
  }

  Future<void> _load() async {
    final cached = AuthImage._cache[widget.path];
    if (cached != null) {
      setState(() => _bytes = cached);
      return;
    }
    try {
      final bytes = await widget.api.client.bytes(widget.path);
      AuthImage._cache[widget.path] = bytes;
      if (mounted) setState(() => _bytes = bytes);
    } on ApiException {
      if (mounted) setState(() => _failed = true);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_bytes != null) {
      return Image.memory(_bytes!, fit: widget.fit, semanticLabel: widget.semanticLabel, gaplessPlayback: true);
    }
    return Container(
      color: VN.rail,
      alignment: Alignment.center,
      child: _failed
          ? const Icon(Icons.broken_image_outlined, color: VN.muted)
          : const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2)),
    );
  }
}
