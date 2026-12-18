import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';
import 'ai_verification_screen.dart';
import 'my_photos_screen.dart';
import 'photo_picker.dart';
import 'review_inbox_screen.dart';
import 'take_photo_screen.dart';

/// Admin, Project manager and Site engineer: projects, photo review and AI verification.
class StaffHome extends StatefulWidget {
  const StaffHome({super.key, required this.session, this.picker = pickPhoto});

  final Session session;
  final PhotoPicker picker;

  @override
  State<StaffHome> createState() => _StaffHomeState();
}

class _StaffHomeState extends State<StaffHome> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final pages = [
      _ProjectsTab(session: widget.session, picker: widget.picker),
      ReviewInboxScreen(session: widget.session),
      AiVerificationScreen(session: widget.session, picker: widget.picker),
    ];
    return Scaffold(
      appBar: AppBar(
        title: const Text('VastuNetra', style: TextStyle(fontWeight: FontWeight.w700)),
        actions: [
          Center(
            child: Padding(
              padding: const EdgeInsets.only(right: 4),
              child: Text(roleLabels[widget.session.role] ?? '', style: const TextStyle(color: Color(0xFFC9D0DA))),
            ),
          ),
          IconButton(tooltip: 'Log out', onPressed: widget.session.logout, icon: const Icon(Icons.logout)),
        ],
      ),
      body: IndexedStack(index: _tab, children: pages),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.domain_outlined), label: 'Projects'),
          NavigationDestination(icon: Icon(Icons.fact_check_outlined), label: 'To review'),
          NavigationDestination(icon: Icon(Icons.auto_awesome_outlined), label: 'AI verification'),
        ],
      ),
    );
  }
}

class _ProjectsTab extends StatefulWidget {
  const _ProjectsTab({required this.session, required this.picker});

  final Session session;
  final PhotoPicker picker;

  @override
  State<_ProjectsTab> createState() => _ProjectsTabState();
}

class _ProjectsTabState extends State<_ProjectsTab> {
  List<Json>? _projects;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final items = await widget.session.api.projects();
      if (mounted) {
        setState(() {
          _projects = items.where((p) => p['status'] != 'cancelled').toList();
          _error = null;
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final first = widget.session.name.split(' ').first;
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(padding: const EdgeInsets.all(16), children: [
        Text('Hello, $first', style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
        const SizedBox(height: 12),
        Row(children: [
          Expanded(
            child: FilledButton.icon(
              onPressed: () => Navigator.of(context)
                  .push(MaterialPageRoute(builder: (_) => TakePhotoScreen(session: widget.session, picker: widget.picker))),
              icon: const Icon(Icons.photo_camera_outlined),
              label: const Text('Upload photo'),
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: OutlinedButton.icon(
              onPressed: () =>
                  Navigator.of(context).push(MaterialPageRoute(builder: (_) => MyPhotosScreen(session: widget.session))),
              icon: const Icon(Icons.photo_library_outlined),
              label: const Text('My photos'),
            ),
          ),
        ]),
        const SizedBox(height: 20),
        const Text('Projects', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
        const SizedBox(height: 10),
        if (_error != null) ErrorBox(_error!, onRetry: _load),
        if (_projects == null && _error == null) const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator())),
        if (_projects != null && _projects!.isEmpty)
          const EmptyState(icon: Icons.domain_outlined, title: 'No projects', text: 'Projects you are a member of appear here.'),
        for (final p in _projects ?? const <Json>[]) ...[_ProjectCard(project: p), const SizedBox(height: 10)],
      ]),
    );
  }
}

class _ProjectCard extends StatelessWidget {
  const _ProjectCard({required this.project});

  final Json project;

  @override
  Widget build(BuildContext context) {
    final verified = (project['verified_progress_percent'] as num?)?.toDouble();
    final reported = (project['progress_percent'] as num?)?.toDouble();
    final delayed = project['delayed_stage_count'] as int? ?? 0;
    return SectionCard(
      title: project['name'] as String,
      trailing: delayed > 0 ? Pill('$delayed overdue', tone: Tone.bad) : null,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text('${project['location'] ?? ''} · ${project['area_count']} areas', style: const TextStyle(color: VN.muted)),
        const SizedBox(height: 12),
        _Bar('Verified', verified, VN.ok),
        const SizedBox(height: 8),
        _Bar('Reported', reported, const Color(0xFF8D97A6)),
        if (verified == null && reported == null)
          const Text('No areas yet, so no progress.', style: TextStyle(color: VN.muted)),
      ]),
    );
  }
}

class _Bar extends StatelessWidget {
  const _Bar(this.label, this.value, this.colour);

  final String label;
  final double? value;
  final Color colour;

  @override
  Widget build(BuildContext context) {
    if (value == null) return const SizedBox.shrink();
    return Row(children: [
      SizedBox(width: 72, child: Text(label, style: const TextStyle(fontSize: 13))),
      Expanded(
        child: ClipRRect(
          borderRadius: BorderRadius.circular(4),
          child: LinearProgressIndicator(value: value! / 100, minHeight: 8, color: colour, backgroundColor: const Color(0xFFEEF0F3)),
        ),
      ),
      SizedBox(width: 48, child: Text('${value!.toStringAsFixed(0)}%', textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w600))),
    ]);
  }
}
