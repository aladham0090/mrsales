// Web-only implementation. Selected via conditional import in open_url.dart,
// so it is never compiled into a non-web build - the lints below don't apply.
// ignore_for_file: avoid_web_libraries_in_flutter, deprecated_member_use
import 'dart:html' as html;

void openUrlInNewTab(Uri url) {
  html.window.open(url.toString(), '_blank');
}
