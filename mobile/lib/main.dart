import 'package:material_ui/material_ui.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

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

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final session = Session(VastuApi(ApiClient(store: const SecureTokenStore())));
  runApp(VastuNetraApp(session: session));
  session.restore();
}

class VastuNetraApp extends StatelessWidget {
  const VastuNetraApp({super.key, required this.session});

  final Session session;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'VastuNetra',
      debugShowCheckedModeBanner: false,
      theme: VN.theme(),
      home: ListenableBuilder(
        listenable: session,
        builder: (context, _) {
          if (session.restoring) {
            return const Scaffold(backgroundColor: VN.slate, body: Center(child: CircularProgressIndicator()));
          }
          if (session.user == null) return LoginScreen(session: session);
          return session.isWorker ? WorkerHome(session: session) : StaffHome(session: session);
        },
      ),
    );
  }
}
