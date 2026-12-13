# Where to Where — iOS

A small SwiftUI + WKWebView shell around the live site
(https://carrliriano.github.io/where-to-where/), display name
"Where to Where", bundle ID `com.carlos.wheretowhere`, iOS 16+.

## Building

1. Open `WhereToWhere.xcodeproj` in Xcode.
2. Select the WhereToWhere target → Signing & Capabilities → pick your
   Team. A free Apple ID "Personal Team" is enough.
3. Run on your iPhone.

Free Personal Team provisioning expires after 7 days; re-run from Xcode to
renew. (That's an Apple restriction, not an app one.)

## Why is there no .ipa to download?

Apple only allows installing `.ipa` files that are signed for your device
(via the App Store, TestFlight, or your own build). An `.ipa` built with
someone else's free signing will not install on your phone, so this repo
ships the project instead — building it takes about two minutes. If you
don't want to build anything, open the live site in Safari and choose
"Add to Home Screen": you get the same app with the same icon.
