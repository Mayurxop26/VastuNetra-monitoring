import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/format.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';
import 'photo_review_screen.dart';

/// Photos waiting for a person, oldest first (same list as the website's "To Review").
class ReviewInboxScreen extends StatefulWidget {
  const ReviewInboxScreen({super.key, required this.session});

  final Session session;

  @override
  State<ReviewInboxScreen> createState() => _ReviewInboxScreenState();
}

class _ReviewInboxScreenState extends State<ReviewInboxScreen> {
  List<Json>? _items;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final data = await widget.session.api.reviewInbox();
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
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(padding: const EdgeInsets.all(16), children: [
        const Text('To review', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
        const SizedBox(height: 4),
        Text(_items == null ? ' ' : '${_items!.length} ${_items!.length == 1 ? 'photo' : 'photos'} waiting', style: const TextStyle(color: VN.muted)),
        const SizedBox(height: 12),
        if (_error != null) ErrorBox(_error!, onRetry: _load),
        if (_items == null && _error == null) const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator())),
        if (_items != null && _items!.isEmpty)
          const EmptyState(icon: Icons.task_alt, title: 'All caught up', text: 'New site photos appear here for review.'),
        for (final item in _items ?? const <Json>[]) ...[
          _InboxRow(
            api: widget.session.api,
            item: item,
            onOpen: () async {
              await Navigator.of(context).push(MaterialPageRoute(
                  builder: (_) => PhotoReviewScreen(
                      session: widget.session,
                      imageId: (item['image'] as Json)['id'] as int,
                      title: (item['image'] as Json)['area_name'] as String?)));
              _load();
            },
          ),
          const SizedBox(height: 10),
        ],
      ]),
    );
  }
}

class _InboxRow extends StatelessWidget {
  const _InboxRow({required this.api, required this.item, required this.onOpen});

  final VastuApi api;
  final Json item;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    final image = item['image'] as Json;
    final workflow = item['workflow'] as Json;
    final suggestion = item['ai_suggestion'] as Json?;
    final auth = workflow['authenticity'] as Json?;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onOpen,
        child: Padding(
          padding: const EdgeInsets.all(10),
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(VN.r1),
              child: SizedBox(width: 92, height: 92, child: AuthImage(api, image['thumbnail_url'] as String)),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(image['area_name'] as String? ?? '', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                Text('${(item['project'] as Json)['name']} · ${shortDateTime(image['uploaded_at'] as String?)}',
                    style: const TextStyle(color: VN.muted, fontSize: 13)),
                Text('by ${(image['uploaded_by'] as Json?)?['name'] ?? '–'}', style: const TextStyle(color: VN.muted, fontSize: 13)),
                const SizedBox(height: 8),
                Wrap(spacing: 6, runSpacing: 6, children: [
                  if (suggestion?['available'] == true)
                    Pill('AI: ${suggestion!['stage_label']} ${pct(suggestion['confidence'] as num?)}',
                        tone: suggestion['needs_manual_review'] == true ? Tone.warn : Tone.info),
                  if (auth?['verdict'] != null)
                    Pill(auth!['verdict_label'] as String, tone: verdictTone(auth['verdict'] as String?)),
                ]),
                const SizedBox(height: 6),
                Text(workflow['label'] as String? ?? '', style: const TextStyle(fontSize: 13)),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}
