import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../api/vastu_api.dart';
import '../session.dart';
import '../ui/format.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';

class MyPaymentsScreen extends StatefulWidget {
  const MyPaymentsScreen({super.key, required this.session});

  final Session session;

  @override
  State<MyPaymentsScreen> createState() => _MyPaymentsScreenState();
}

class _MyPaymentsScreenState extends State<MyPaymentsScreen> {
  Json? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final data = await widget.session.api.myPayments();
      if (mounted) setState(() => _data = data);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = (_data?['items'] as List? ?? const []).cast<Json>();
    return Scaffold(
      appBar: AppBar(title: const Text('My payments')),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          if (_error != null) ErrorBox(_error!, onRetry: _load),
          if (_data == null && _error == null) const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator())),
          if (_data != null) ...[
            Row(children: [
              _Total('Paid', money(_data!['approved_total'] as String?), VN.okBg, VN.okFg),
              const SizedBox(width: 10),
              _Total('Waiting', money(_data!['pending_total'] as String?), VN.warnBg, VN.warnFg),
            ]),
            const SizedBox(height: 16),
            if (items.isEmpty)
              const EmptyState(icon: Icons.account_balance_wallet_outlined, title: 'No payments yet', text: 'Your labour payments appear here.'),
            for (final p in items)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Card(
                  child: ListTile(
                    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
                    title: Text(money(p['amount'] as String?), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                    subtitle: Text('${shortDate(p['date'] as String?)} · ${p['days']} days × ${money(p['rate'] as String?)}\n'
                        '${(p['project'] as Json)['name']} · ${p['payment_mode_label']}'),
                    isThreeLine: true,
                    trailing: Pill(
                      switch (p['status']) { 'approved' => 'Paid', 'rejected' => 'Rejected', _ => 'Waiting' },
                      tone: switch (p['status']) { 'approved' => Tone.ok, 'rejected' => Tone.bad, _ => Tone.warn },
                    ),
                  ),
                ),
              ),
          ],
        ]),
      ),
    );
  }
}

class _Total extends StatelessWidget {
  const _Total(this.label, this.value, this.bg, this.fg);

  final String label;
  final String value;
  final Color bg;
  final Color fg;

  @override
  Widget build(BuildContext context) => Expanded(
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(VN.r2)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(label, style: TextStyle(color: fg, fontSize: 14)),
            const SizedBox(height: 4),
            FittedBox(child: Text(value, style: TextStyle(color: fg, fontSize: 22, fontWeight: FontWeight.w700))),
          ]),
        ),
      );
}
