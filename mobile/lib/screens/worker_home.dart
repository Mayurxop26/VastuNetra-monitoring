import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/strata.dart';
import '../ui/theme.dart';
import 'assistant_screen.dart';
import 'my_payments_screen.dart';
import 'my_photos_screen.dart';
import 'photo_picker.dart';
import 'take_photo_screen.dart';

/// The Worker screen stays very simple (project rule): a greeting, three big buttons, three counts.
class WorkerHome extends StatefulWidget {
  const WorkerHome({super.key, required this.session, this.picker = pickPhoto});

  final Session session;
  final PhotoPicker picker;

  @override
  State<WorkerHome> createState() => _WorkerHomeState();
}

class _WorkerHomeState extends State<WorkerHome> {
  Map<String, int>? _counts;

  @override
  void initState() {
    super.initState();
    _loadCounts();
  }

  Future<void> _loadCounts() async {
    try {
      final data = await widget.session.api.mySubmissions();
      final counts = {'approved': 0, 'waiting': 0, 'rejected': 0};
      for (final item in (data['items'] as List).cast<Json>()) {
        final step = (item['workflow'] as Json)['step'];
        if (step == 'approved') {
          counts['approved'] = counts['approved']! + 1;
        } else if (step == 'rejected') {
          counts['rejected'] = counts['rejected']! + 1;
        } else {
          counts['waiting'] = counts['waiting']! + 1;
        }
      }
      if (mounted) setState(() => _counts = counts);
    } on ApiException {
      if (mounted) setState(() => _counts = null);
    }
  }

  /// Pages named in an assistant answer.
  bool _openPage(String page) {
    final nav = Navigator.of(context);
    Widget? screen = switch (page) {
      'my_photos' => MyPhotosScreen(session: widget.session),
      'my_payments' => MyPaymentsScreen(session: widget.session),
      'upload' => TakePhotoScreen(session: widget.session, picker: widget.picker),
      _ => null,
    };
    if (page == 'dashboard') {
      nav.popUntil((r) => r.isFirst);
      return true;
    }
    if (screen == null) return false;
    nav.push(MaterialPageRoute(builder: (_) => screen));
    return true;
  }

  Future<void> _open(Widget screen) async {
    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => screen));
    _loadCounts();
  }

  @override
  Widget build(BuildContext context) {
    final first = widget.session.name.split(' ').first;
    return Scaffold(
      body: Column(children: [
        Container(
          width: double.infinity,
          color: VN.night,
          padding: EdgeInsets.fromLTRB(20, MediaQuery.of(context).padding.top + 14, 8, 22),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              const StrataMark(size: 26),
              const SizedBox(width: 10),
              const Expanded(
                child: Text('VastuNetra',
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w700)),
              ),
              IconButton(
                tooltip: VN.isDark ? 'Light mode' : 'Dark mode',
                onPressed: () => widget.session.setTheme(VN.isDark ? 'light' : 'dark'),
                icon: Icon(VN.isDark ? Icons.light_mode_outlined : Icons.dark_mode_outlined, color: VN.onInkMuted),
              ),
              TextButton.icon(
                onPressed: widget.session.logout,
                icon: const Icon(Icons.logout, size: 18, color: VN.onInkMuted),
                label: const Text('Log out', style: TextStyle(color: VN.onInkMuted)),
              ),
            ]),
            const SizedBox(height: 18),
            Text('Namaste, $first',
                style: const TextStyle(color: Colors.white, fontSize: 32, fontWeight: FontWeight.w700, height: 1.1)),
            const SizedBox(height: 4),
            const Text('What do you want to do today?', style: TextStyle(color: VN.onInkMuted, fontSize: 16)),
          ]),
        ),
        // the eight stage colours as a thin band under the header
        Row(children: [
          for (final s in VN.stageOrder) Expanded(child: Container(height: 5, color: VN.stage(s))),
        ]),
        Expanded(
          child: RefreshIndicator(
            onRefresh: _loadCounts,
            child: ListView(padding: const EdgeInsets.all(20), children: [
              _BigButton(
                icon: Icons.photo_camera_outlined,
                title: 'Take photo',
                subtitle: "Show today's work",
                primary: true,
                onTap: () => _open(TakePhotoScreen(session: widget.session, picker: widget.picker)),
              ),
              const SizedBox(height: 12),
              _BigButton(
                icon: Icons.photo_library_outlined,
                title: 'My photos',
                badge: (_counts?['waiting'] ?? 0) > 0 ? '${_counts!['waiting']} waiting' : null,
                onTap: () => _open(MyPhotosScreen(session: widget.session)),
              ),
              const SizedBox(height: 12),
              _BigButton(
                icon: Icons.currency_rupee,
                title: 'My payments',
                onTap: () => _open(MyPaymentsScreen(session: widget.session)),
              ),
              const SizedBox(height: 12),
              _BigButton(
                icon: Icons.chat_bubble_outline,
                title: 'Ask VastuNetra',
                subtitle: 'Your photos and payments',
                onTap: () => _open(AssistantScreen(session: widget.session, standalone: true, onOpenPage: _openPage)),
              ),
              const SizedBox(height: 26),
              Text('My photos', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: VN.ink2)),
              const SizedBox(height: 10),
              Container(
                decoration: BoxDecoration(color: VN.panel, border: Border.all(color: VN.line), borderRadius: BorderRadius.circular(VN.r2)),
                child: IntrinsicHeight(
                  child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    _Count('Approved', _counts?['approved'], VN.okFg),
                    const VerticalDivider(width: 1),
                    _Count('Waiting', _counts?['waiting'], VN.warnFg),
                    const VerticalDivider(width: 1),
                    _Count('Retake', _counts?['rejected'], VN.badFg),
                  ]),
                ),
              ),
            ]),
          ),
        ),
      ]),
    );
  }
}

class _BigButton extends StatelessWidget {
  const _BigButton({required this.icon, required this.title, this.subtitle, this.badge, this.primary = false, required this.onTap});

  final IconData icon;
  final String title;
  final String? subtitle;
  final String? badge;
  final bool primary;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final fg = primary ? VN.onPrimary : VN.ink;
    return Material(
      color: primary ? VN.ink : VN.panel,
      borderRadius: BorderRadius.circular(VN.r2),
      child: InkWell(
        borderRadius: BorderRadius.circular(VN.r2),
        onTap: onTap,
        child: Container(
          constraints: BoxConstraints(minHeight: primary ? 112 : 80),
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(VN.r2),
            border: Border.all(color: primary ? VN.ink : VN.ruleStrong, width: 1.5),
          ),
          child: Row(children: [
            Icon(icon, size: primary ? 40 : 30, color: fg),
            const SizedBox(width: 16),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                Text(title, style: TextStyle(fontSize: primary ? 24 : 20, fontWeight: FontWeight.w700, color: fg)),
                if (subtitle != null) Text(subtitle!, style: TextStyle(fontSize: 15, color: fg.withValues(alpha: 0.72))),
              ]),
            ),
            if (badge != null) StatusMark(badge!, colour: VN.warnFg, size: 15),
            if (badge == null) Icon(Icons.chevron_right, color: primary ? fg.withValues(alpha: 0.72) : VN.muted),
          ]),
        ),
      ),
    );
  }
}

class _Count extends StatelessWidget {
  const _Count(this.label, this.value, this.colour);

  final String label;
  final int? value;
  final Color colour;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(value?.toString() ?? '–', style: VN.figure(34, colour: (value ?? 0) > 0 ? colour : VN.ink)),
          const SizedBox(height: 4),
          StatusMark(label, colour: colour, size: 14),
        ]),
      ),
    );
  }
}
