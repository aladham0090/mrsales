import 'dart:ui';

/// Mr.Sales design tokens - warm, muted "quiet luxury" palette.
///
/// Values are the same OKLCH-derived colors used in the approved design
/// concept, converted to sRGB hex for Flutter's Color API.
class ColorConstant {
  // Backwards-compatible aliases used across the existing Laza-derived
  // screens (splash/intro/auth/product/etc).
  static Color primary = accent;
  static Color scaffoldDark = bgDark;
  static Color manatee = inkFaint;

  // Backgrounds
  static const Color bg = Color(0xfff8f6f2);
  static const Color surface = Color(0xfffdfcfa);
  static const Color surface2 = Color(0xffefece5);
  static const Color bgDark = Color(0xff211d19);
  static const Color bgDark2 = Color(0xff17140f);

  // Ink (text)
  static const Color ink = Color(0xff2b2622);
  static const Color inkSoft = Color(0xff6c6259);
  static const Color inkFaint = Color(0xff9b9086);
  static const Color inkOnDark = Color(0xfff5f1ea);
  static const Color inkOnDarkSoft = Color(0xffbdb2a3);

  // Accent - deep amber/terracotta
  static const Color accent = Color(0xffb15a2f);
  static const Color accentDark = Color(0xff8f4423);
  static const Color accentSoft = Color(0xffedd9c7);

  // Status
  static const Color good = Color(0xff4f9d5e);

  static const Color line = Color(0xffe4ddd2);
}