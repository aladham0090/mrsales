import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Local on/off preference for notifications. There is no push-notification
/// delivery yet (planned for V2, per the owner's spec) - this flag only
/// controls whether the app *would* show them once that exists, and is
/// persisted the same way [ThemeNotifier] persists theme mode.
class NotificationPrefs extends ChangeNotifier {
  static const _key = 'notificationsEnabled';

  SharedPreferences? _prefs;
  bool _enabled = true;

  bool get enabled => _enabled;

  NotificationPrefs() {
    _load();
  }

  Future<void> setEnabled(bool value) async {
    await _initPrefs();
    await _prefs?.setBool(_key, value);
    _enabled = value;
    notifyListeners();
  }

  Future<void> _initPrefs() async {
    _prefs ??= await SharedPreferences.getInstance();
  }

  Future<void> _load() async {
    await _initPrefs();
    _enabled = _prefs?.getBool(_key) ?? true;
    notifyListeners();
  }
}
