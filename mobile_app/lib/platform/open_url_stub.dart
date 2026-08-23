// Non-web fallback. Selected via conditional import in open_url.dart when
// dart:html is unavailable. This app is web-only today; a real mobile/
// desktop target should replace this with a proper launcher.
void openUrlInNewTab(Uri url) {
  throw UnsupportedError('Opening a URL in a new tab is only supported on web.');
}
