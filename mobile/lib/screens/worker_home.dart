import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/theme.dart';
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
          padding: EdgeInsets.fromLTRB(20, MediaQuery.of(context).padding.top + 16, 8, 24),
          decoration: const BoxDecoration(
            color: VN.slate,
            borderRadius: BorderRadius.vertical(bottom: Radius.circular(24)),
          ),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Container(
                width: 34,
                height: 34,
                alignment: Alignment.center,
                decoration: BoxDecoration(color: VN.amber, borderRadius: BorderRadius.circular(9)),
                child: const Text('VN', style: TextStyle(color: VN.onAmber, fontWeight: FontWeight.w800)),
              ),
              const Spacer(),
              IconButton(
                tooltip: 'Log out',
                onPressed: widget.session.logout,
                icon: const Icon(Icons.logout, color: Color(0xFFC9D0DA)),
              ),
            ]),
            const SizedBox(height: 14),
            Text('Namaste, $first',
                style: const TextStyle(color: Colors.white, fontSize: 28, fontWeight: FontWeight.w700)),
            const Text('What do you want to do today?', style: TextStyle(color: Color(0xFFC9D0DA), fontSize: 16)),
          ]),
        ),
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
              const SizedBox(height: 14),
              _BigButton(
                icon: Icons.photo_library_outlined,
                title: 'My photos',
                badge: (_counts?['waiting'] ?? 0) > 0 ? '${_counts!['waiting']} waiting' : null,
                onTap: () => _open(MyPhotosScreen(session: widget.session)),
              ),
              const SizedBox(height: 14),
              _BigButton(
                icon: Icons.account_balance_wallet_outlined,
                title: 'My payments',
                onTap: () => _open(MyPaymentsScreen(session: widget.session)),
              ),
              const SizedBox(height: 22),
              const Text('My photos', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: Color(0xFF3A4454))),
              const SizedBox(height: 10),
              Row(children: [
                _Count('Approved', _counts?['approved'], VN.okBg, VN.okFg),
                const SizedBox(width: 10),
                _Count('Waiting', _counts?['waiting'], VN.warnBg, VN.warnFg),
                const SizedBox(width: 10),
                _Count('Retake', _counts?['rejected'], VN.badBg, VN.badFg),
              ]),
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
    return Material(
      color: primary ? VN.amber : Colors.white,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: onTap,
        child: Container(
          constraints: BoxConstraints(minHeight: primary ? 112 : 84),
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(20),
            border: primary ? null : Border.all(color: const Color(0xFFDCE0E6), width: 1.5),
          ),
          child: Row(children: [
            Icon(icon, size: primary ? 40 : 32, color: primary ? VN.onAmber : VN.ink),
            const SizedBox(width: 16),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                Text(title,
                    style: TextStyle(fontSize: primary ? 22 : 20, fontWeight: FontWeight.w700, color: primary ? VN.onAmber : VN.ink)),
                if (subtitle != null) Text(subtitle!, style: const TextStyle(fontSize: 15, color: VN.onAmber)),
              ]),
            ),
            if (badge != null)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(color: VN.warnBg, borderRadius: BorderRadius.circular(999)),
                child: Text(badge!, style: const TextStyle(color: VN.warnFg, fontWeight: FontWeight.w600)),
              ),
          ]),
        ),
      ),
    );
  }
}

class _Count extends StatelessWidget {
  const _Count(this.label, this.value, this.bg, this.fg);

  final String label;
  final int? value;
  final Color bg;
  final Color fg;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 14),
        decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(16)),
        child: Column(children: [
          Text(value?.toString() ?? '–', style: TextStyle(fontSize: 26, fontWeight: FontWeight.w700, color: fg)),
          Text(label, style: TextStyle(fontSize: 14, color: fg)),
        ]),
      ),
    );
  }
}
