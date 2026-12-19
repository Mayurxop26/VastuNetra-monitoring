import 'package:flutter/foundation.dart';

import 'api/api_client.dart';
import 'api/vastu_api.dart';

const roleAdmin = 'admin';
const roleProjectManager = 'project_manager';
const roleSiteEngineer = 'site_engineer';
const roleWorker = 'worker';

const roleLabels = {
  roleAdmin: 'Admin',
  roleProjectManager: 'Project manager',
  roleSiteEngineer: 'Site engineer',
  roleWorker: 'Worker',
};

/// Who is logged in. Screens listen to it; logging out anywhere returns to the login screen.
class Session extends ChangeNotifier {
  Session(this.api) {
    api.client.onSessionExpired = () {
      user = null;
      notice = 'Your session ended. Please log in again.';
      notifyListeners();
    };
  }

  final VastuApi api;
  Json? user;

  /// Colour theme: 'system' (follow the phone), 'light' or 'dark'. Saved on the account so the website
  /// and the app match, and on the phone so the login screen already uses it.
  static const keyTheme = 'theme';
  static const themes = ['system', 'light', 'dark'];
  String theme = 'system';
  bool restoring = true;
  String? notice;

  String get role => user?['role'] as String? ?? '';
  String get name => user?['name'] as String? ?? '';
  bool get isWorker => role == roleWorker;

  /// Effective Site Engineer or above may review photos and run AI verification.
  bool get canReview => role == roleAdmin || role == roleProjectManager || role == roleSiteEngineer;

  Future<void> restore() async {
    await api.client.load();
    final saved = await api.client.store.read(keyTheme);
    if (themes.contains(saved)) theme = saved!;
    if (api.client.hasSession && api.client.server != null) {
      try {
        user = await api.me();
      } on ApiException {
        user = null;
      }
    }
    _takeAccountTheme();
    restoring = false;
    notifyListeners();
  }

  Future<void> login(String server, String email, String password) async {
    await api.client.setServer(server);
    final data = await api.login(email.trim(), password);
    await api.client.saveTokens(access: data['access_token'] as String?, refresh: data['refresh_token'] as String?);
    user = data['user'] as Json;
    _takeAccountTheme();
    notice = null;
    notifyListeners();
  }

  void _takeAccountTheme() {
    final t = user?['theme'];
    if (t is String && themes.contains(t)) {
      theme = t;
      api.client.store.write(keyTheme, t);
    }
  }

  /// Switch at once; then save on the account. If saving fails the phone still keeps the choice.
  Future<void> setTheme(String value) async {
    if (!themes.contains(value)) return;
    theme = value;
    if (user != null) user = {...user!, 'theme': value};
    notifyListeners();
    await api.client.store.write(keyTheme, value);
    if (user == null) return;
    try {
      user = await api.setPreferences({'theme': value});
    } on ApiException {
      // offline or an older backend: the choice stays on this phone
    }
  }

  Future<void> logout() async {
    try {
      await api.logout(await api.client.store.read(ApiClient.keyRefresh));
    } on ApiException {
      // Logging out locally still works when the server is unreachable.
    }
    await api.client.clearTokens();
    user = null;
    notifyListeners();
  }
}
