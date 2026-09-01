# Flutter / Dart embedding — keep the engine entrypoints R8 cannot see.
-keep class io.flutter.app.** { *; }
-keep class io.flutter.plugin.**  { *; }
-keep class io.flutter.util.**  { *; }
-keep class io.flutter.view.**  { *; }
-keep class io.flutter.**  { *; }
-keep class io.flutter.plugins.**  { *; }
-dontwarn io.flutter.embedding.**

# Common: keep annotations and native-callable members.
-keepattributes *Annotation*
-keepclasseswithmembernames class * {
    native <methods>;
}

# Gson / reflection-based JSON (if any plugin pulls it in) — harmless to keep.
-keepattributes Signature
-keepattributes EnclosingMethod
-keepattributes InnerClasses

# Play Core (deferred components) — referenced by the Flutter embedding even
# when the app does not use dynamic feature modules.
-dontwarn com.google.android.play.core.**
-keep class com.google.android.play.core.** { *; }
