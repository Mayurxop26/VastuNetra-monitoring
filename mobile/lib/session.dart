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
  bool restoring = true;
  String? notice;

  String get role => user?['role'] as String? ?? '';
  String get name => user?['name'] as String? ?? '';
  bool get isWorker => role == roleWorker;

  /// Effective Site Engineer or above may review photos and run AI verification.
  bool get canReview => role == roleAdmin || role == roleProjectManager || role == roleSiteEngineer;

  Future<void> restore() async {
    await api.client.load();
    if (api.client.hasSession && api.client.server != null) {
      try {
        user = await api.me();
      } on ApiException {
        user = null;
      }
    }
    restoring = false;
    notifyListeners();
  }

  Future<void> login(String server, String email, String password) async {
    await api.client.setServer(server);
    final data = await api.login(email.trim(), password);
    await api.client.saveTokens(access: data['access_token'] as String?, refresh: data['refresh_token'] as String?);
    user = data['user'] as Json;
    notice = null;
    notifyListeners();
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
