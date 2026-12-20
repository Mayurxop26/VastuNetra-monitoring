import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/strata.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';
import 'ai_verification_screen.dart';
import 'assistant_screen.dart';
import 'my_payments_screen.dart';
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

  /// Pages named in an assistant answer: switch tab or open the screen. Pages only on the website -> false.
  bool _openPage(String page) {
    void push(Widget w) => Navigator.of(context).push(MaterialPageRoute(builder: (_) => w));
    switch (page) {
      case 'projects' || 'project' || 'dashboard':
        setState(() => _tab = 0);
      case 'review':
        setState(() => _tab = 1);
      case 'ai_verification':
        setState(() => _tab = 2);
      case 'my_photos':
        push(MyPhotosScreen(session: widget.session));
      case 'my_payments':
        push(MyPaymentsScreen(session: widget.session));
      case 'upload':
        push(TakePhotoScreen(session: widget.session, picker: widget.picker));
      default:
        return false;
    }
    return true;
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      _ProjectsTab(session: widget.session, picker: widget.picker),
      ReviewInboxScreen(session: widget.session),
      AiVerificationScreen(session: widget.session, picker: widget.picker),
      AssistantScreen(session: widget.session, onOpenPage: _openPage),
    ];
    return Scaffold(
      appBar: AppBar(
        titleSpacing: 16,
        title: const Row(children: [
          StrataMark(size: 22),
          SizedBox(width: 10),
          Flexible(child: Text('VastuNetra', overflow: TextOverflow.ellipsis)),
        ]),
        actions: [
          Center(
            child: Padding(
              padding: const EdgeInsets.only(right: 4),
              child: Text(roleLabels[widget.session.role] ?? '', style: TextStyle(color: VN.muted, fontSize: 14)),
            ),
          ),
          PopupMenuButton<String>(
            tooltip: 'Colour theme',
            icon: Icon(VN.isDark ? Icons.dark_mode_outlined : Icons.light_mode_outlined),
            initialValue: widget.session.theme,
            onSelected: widget.session.setTheme,
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'light', child: Text('Light')),
              PopupMenuItem(value: 'dark', child: Text('Dark')),
              PopupMenuItem(value: 'system', child: Text('Same as phone')),
            ],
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
          NavigationDestination(icon: Icon(Icons.chat_bubble_outline), label: 'Ask'),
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
        Text('Hello, $first', style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w700, height: 1.1)),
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
        const Text('Projects', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
        const SizedBox(height: 2),
        Text('Verified is signed off by a PM; reported is the site team\'s stage status.',
            style: TextStyle(fontSize: 13, color: VN.muted)),
        const SizedBox(height: 12),
        if (_error != null) ErrorBox(_error!, onRetry: _load),
        if (_projects == null && _error == null) const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator())),
        if (_projects != null && _projects!.isEmpty)
          const EmptyState(icon: Icons.domain_outlined, title: 'No projects', text: 'Projects you are a member of appear here.'),
        for (final p in _projects ?? const <Json>[]) ...[_ProjectCard(project: p, api: widget.session.api), const SizedBox(height: 10)],
      ]),
    );
  }
}

class _ProjectCard extends StatefulWidget {
  const _ProjectCard({required this.project, required this.api});

  final Json project;
  final VastuApi api;

  @override
  State<_ProjectCard> createState() => _ProjectCardState();
}

class _ProjectCardState extends State<_ProjectCard> {
  List<Json>? _areas;

  @override
  void initState() {
    super.initState();
    _loadAreas();
  }

  Future<void> _loadAreas() async {
    try {
      final p = await widget.api.project(widget.project['id'] as int);
      if (mounted) setState(() => _areas = ((p['areas'] as List?) ?? const []).cast<Json>());
    } on ApiException {
      // The stage bars are extra detail; the card still shows the project figures.
    }
  }

  @override
  Widget build(BuildContext context) {
    final project = widget.project;
    final verified = (project['verified_progress_percent'] as num?)?.toDouble();
    final reported = (project['progress_percent'] as num?)?.toDouble();
    final delayed = project['delayed_stage_count'] as int? ?? 0;
    return SectionCard(
      title: project['name'] as String,
      trailing: delayed > 0 ? Pill('$delayed overdue', tone: Tone.bad) : null,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text('${project['location'] ?? ''} · ${project['area_count']} areas', style: TextStyle(color: VN.muted)),
        const SizedBox(height: 12),
        if (verified == null && reported == null)
          Text('No areas yet, so no progress.', style: TextStyle(color: VN.muted))
        else
          LevelLine(verified: verified, reported: reported),
        for (final a in _areas ?? const <Json>[])
          if ((a['stages'] as List?)?.isNotEmpty ?? false) ...[
            const Padding(padding: EdgeInsets.symmetric(vertical: 10), child: Divider()),
            Text(a['name'] as String? ?? 'Area', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            StageStrata(stages: (a['stages'] as List).cast<Json>()),
          ],
      ]),
    );
  }
}
