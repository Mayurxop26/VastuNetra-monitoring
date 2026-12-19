import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../session.dart';
import '../ui/strata.dart';
import '../ui/theme.dart';
import '../ui/widgets.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.session});

  final Session session;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _server = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _showPassword = false;
  bool _busy = false;
  String? _error;
  Map<String, String?> _fieldErrors = {};

  @override
  void initState() {
    super.initState();
    // In the browser the app is served next to the API, so its own address is the server address.
    _server.text = widget.session.api.client.server ?? (kIsWeb ? Uri.base.origin : '');
  }

  @override
  void dispose() {
    _server.dispose();
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final errors = <String, String?>{
      'server': _server.text.trim().isEmpty ? 'Enter the laptop address, e.g. 192.168.1.5:5000' : null,
      'email': _email.text.trim().isEmpty ? 'Enter your email.' : null,
      'password': _password.text.isEmpty ? 'Enter your password.' : null,
    };
    if (errors.values.any((e) => e != null)) {
      setState(() {
        _fieldErrors = errors;
        _error = null;
      });
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
      _fieldErrors = {};
    });
    try {
      await widget.session.login(_server.text, _email.text, _password.text);
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _error = e.message;
          _fieldErrors = {'email': e.fieldError('email'), 'password': e.fieldError('password')};
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final notice = widget.session.notice;
    return Scaffold(
      backgroundColor: VN.ground,
      body: ListView(
        padding: EdgeInsets.zero,
        children: [
          // dark band with the stage layers: what VastuNetra checks
          Container(
            color: VN.ink,
            padding: EdgeInsets.fromLTRB(24, MediaQuery.of(context).padding.top + 24, 24, 26),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Row(children: [
                StrataMark(size: 30),
                SizedBox(width: 12),
                Text('VastuNetra', style: TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w700)),
              ]),
              const SizedBox(height: 26),
              const Text('Every stage, checked against its photograph.',
                  style: TextStyle(color: Colors.white, fontSize: 26, fontWeight: FontWeight.w700, height: 1.15)),
              const SizedBox(height: 10),
              const Text(
                  'Each site photo is compared with the last approved one. AI suggests the stage with a confidence score, '
                  'checks the photo for edits, and a person signs it off.',
                  style: TextStyle(color: VN.onInkMuted, fontSize: 15, height: 1.4)),
            ]),
          ),
          Row(children: [for (final s in VN.stageOrder) Expanded(child: Container(height: 5, color: VN.stage(s)))]),
          Padding(
            padding: const EdgeInsets.fromLTRB(24, 28, 24, 24),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Container(height: 3, color: VN.ink),
              const SizedBox(height: 14),
              AutofillGroup(
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  const Text('Log in', style: TextStyle(fontSize: 34, fontWeight: FontWeight.w700, height: 1.1)),
                  const SizedBox(height: 18),
                  if (notice != null) ...[ErrorBox(notice), const SizedBox(height: 12)],
                  TextField(
                    controller: _server,
                    keyboardType: TextInputType.url,
                    decoration: InputDecoration(
                      labelText: 'Server address',
                      hintText: '192.168.1.5:5000',
                      helperText: 'The laptop running the backend (same Wi-Fi)',
                      prefixIcon: const Icon(Icons.dns_outlined),
                      errorText: _fieldErrors['server'],
                    ),
                  ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: _email,
                    keyboardType: TextInputType.emailAddress,
                    autofillHints: const [AutofillHints.email],
                    decoration: InputDecoration(
                      labelText: 'Email',
                      hintText: 'name@company.com',
                      prefixIcon: const Icon(Icons.mail_outline),
                      errorText: _fieldErrors['email'],
                    ),
                  ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: _password,
                    obscureText: !_showPassword,
                    autofillHints: const [AutofillHints.password],
                    onSubmitted: (_) => _submit(),
                    decoration: InputDecoration(
                      labelText: 'Password',
                      prefixIcon: const Icon(Icons.lock_outline),
                      errorText: _fieldErrors['password'],
                      suffixIcon: IconButton(
                        tooltip: _showPassword ? 'Hide password' : 'Show password',
                        icon: Icon(_showPassword ? Icons.visibility_off_outlined : Icons.visibility_outlined),
                        onPressed: () => setState(() => _showPassword = !_showPassword),
                      ),
                    ),
                  ),
                  if (_error != null) ...[const SizedBox(height: 14), ErrorBox(_error!)],
                  const SizedBox(height: 18),
                  FilledButton(
                    onPressed: _busy ? null : _submit,
                    child: _busy
                        ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                        : const Text('Log in'),
                  ),
                ]),
              ),
              const SizedBox(height: 16),
              const Text('New workers register on the website; the Admin assigns roles.',
                  textAlign: TextAlign.center, style: TextStyle(color: VN.muted, fontSize: 13)),
            ]),
          ),
        ],
      ),
    );
  }
}
