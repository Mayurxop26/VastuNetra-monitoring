import 'package:material_ui/material_ui.dart';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api/api_client.dart';
import 'api/vastu_api.dart';
import 'screens/login_screen.dart';
import 'screens/staff_home.dart';
import 'screens/worker_home.dart';
import 'session.dart';
import 'ui/theme.dart';

/// Tokens and the server address live in the phone's secure storage (Android Keystore).
class SecureTokenStore implements TokenStore {
  const SecureTokenStore();

  static const _storage = FlutterSecureStorage();

  @override
  Future<String?> read(String key) => _storage.read(key: key);

  @override
  Future<void> write(String key, String? value) =>
      value == null ? _storage.delete(key: key) : _storage.write(key: key, value: value);
}

/// Web build: browser storage (localStorage), like the website. Secure storage needs HTTPS,
/// and the phone opens the app from the laptop over plain http on the Wi-Fi.
class BrowserTokenStore implements TokenStore {
  const BrowserTokenStore();

  @override
  Future<String?> read(String key) async => (await SharedPreferences.getInstance()).getString(key);

  @override
  Future<void> write(String key, String? value) async {
    final prefs = await SharedPreferences.getInstance();
    if (value == null) {
      await prefs.remove(key);
    } else {
      await prefs.setString(key, value);
    }
  }
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final TokenStore store = kIsWeb ? const BrowserTokenStore() : const SecureTokenStore();
  final session = Session(VastuApi(ApiClient(store: store)));
  runApp(VastuNetraApp(session: session));
  session.restore();
}

class VastuNetraApp extends StatefulWidget {
  const VastuNetraApp({super.key, required this.session});

  final Session session;

  @override
  State<VastuNetraApp> createState() => _VastuNetraAppState();
}

class _VastuNetraAppState extends State<VastuNetraApp> with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// The phone switched between day and night: matters while the theme follows the phone.
  @override
  void didChangePlatformBrightness() => setState(() {});

  bool _dark(String theme) => switch (theme) {
        'dark' => true,
        'light' => false,
        _ => WidgetsBinding.instance.platformDispatcher.platformBrightness == Brightness.dark,
      };

  @override
  Widget build(BuildContext context) {
    final session = widget.session;
    return ListenableBuilder(
      listenable: session,
      builder: (context, _) {
        final dark = _dark(session.theme);
        VN.useDark(dark);
        // The key rebuilds every screen with the new colours when the mode changes.
        return MaterialApp(
          key: ValueKey(dark),
          title: 'VastuNetra',
          debugShowCheckedModeBanner: false,
          theme: VN.theme(),
          home: Builder(builder: (context) {
            if (session.restoring) {
              return const Scaffold(backgroundColor: VN.night, body: Center(child: CircularProgressIndicator()));
            }
            if (session.user == null) return LoginScreen(session: session);
            return session.isWorker ? WorkerHome(session: session) : StaffHome(session: session);
          }),
        );
      },
    );
  }
}
