import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/format.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';

/// The photos this user uploaded and where each one is now (computed by the server, never guessed).
class MyPhotosScreen extends StatefulWidget {
  const MyPhotosScreen({super.key, required this.session});

  final Session session;

  @override
  State<MyPhotosScreen> createState() => _MyPhotosScreenState();
}

Tone stepTone(String? step) => switch (step) {
      'approved' => Tone.ok,
      'rejected' => Tone.bad,
      'authenticity_review' => Tone.warn,
      'ai_analysis' || 'authenticity_check' => Tone.info,
      _ => Tone.neutral,
    };

String stepShortLabel(String? step) => switch (step) {
      'approved' => 'Approved',
      'rejected' => 'Retake needed',
      'ai_analysis' => 'AI checking',
      'authenticity_check' => 'Checking photo',
      'authenticity_review' => 'Extra check',
      'site_review' => 'Waiting for engineer',
      _ => 'Waiting',
    };

class _MyPhotosScreenState extends State<MyPhotosScreen> {
  List<Json>? _items;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final data = await widget.session.api.mySubmissions();
      if (mounted) {
        setState(() {
          _items = (data['items'] as List).cast<Json>();
          _error = null;
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('My photos')),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          if (_error != null) ErrorBox(_error!, onRetry: _load),
          if (_items == null && _error == null) const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator())),
          if (_items != null && _items!.isEmpty)
            const EmptyState(icon: Icons.photo_camera_outlined, title: 'No photos yet', text: 'Photos you take appear here with their status.'),
          for (final item in _items ?? const <Json>[]) ...[_PhotoRow(api: widget.session.api, item: item), const SizedBox(height: 10)],
        ]),
      ),
    );
  }
}

class _PhotoRow extends StatelessWidget {
  const _PhotoRow({required this.api, required this.item});

  final VastuApi api;
  final Json item;

  @override
  Widget build(BuildContext context) {
    final image = item['image'] as Json;
    final workflow = item['workflow'] as Json;
    final step = workflow['step'] as String?;
    final note = image['status_note'] as String?;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(10),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(VN.r1),
            child: SizedBox(width: 84, height: 84, child: AuthImage(api, image['thumbnail_url'] as String)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(image['area_name'] as String? ?? '', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
              Text('${image['stage_label']} · ${shortDateTime(image['uploaded_at'] as String?)}',
                  style: const TextStyle(color: VN.muted, fontSize: 13)),
              const SizedBox(height: 8),
              Pill(stepShortLabel(step), tone: stepTone(step)),
              if (step == 'rejected' && note != null) ...[
                const SizedBox(height: 6),
                Text('Reason: $note', style: const TextStyle(color: VN.badFg, fontSize: 14)),
              ],
            ]),
          ),
        ]),
      ),
    );
  }
}
