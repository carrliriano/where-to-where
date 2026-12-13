# Where to Where — Android

A single-activity WebView wrapper around the live site
(https://carrliriano.github.io/where-to-where/), package
`com.carlos.wheretowhere`, min SDK 24, target SDK 34.

**Just want the app?** Download the signed APK from the repository's
[Releases](https://github.com/carrliriano/where-to-where/releases) and
sideload it — no build needed.

## Building

The project is intentionally minimal — no Gradle wrapper is checked in. Two
easy routes:

1. **Android Studio:** create a new "No Activity" project with package
   `com.carlos.wheretowhere`, then copy `AndroidManifest.xml`, `src/` and
   `res/` from this folder over the generated ones.
2. **Command line:** the APK was originally built with the bare SDK tools
   (aapt2 → javac → d8 → zipalign → apksigner). Any standard pipeline works;
   the app is one Java file with no dependencies.

Signing keys are (obviously) not in this repo — generate your own keystore
and sign with it. Because the app is a WebView shell, site updates never
require an APK update.
