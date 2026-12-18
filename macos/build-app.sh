#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/.sentineltrace-build"
APP="$BUILD/Sentinel Trace.app"
ICONSET="$BUILD/SentinelTrace.iconset"

if [[ "$(uname -s)" != "Darwin" ]]; then echo "Run this builder on macOS."; exit 1; fi
if ! command -v swiftc >/dev/null 2>&1 || ! command -v iconutil >/dev/null 2>&1; then
  echo "Install Xcode Command Line Tools first: xcode-select --install"; exit 1
fi
ICON=""
if [[ "$#" -gt 0 ]]; then
  ICON="$1"
else
  ICON="$(osascript <<'APPLESCRIPT'
try
  set f to choose file with prompt "Choose the downloaded Sentinel Trace app icon (PNG)"
  POSIX path of f
on error number -128
  return ""
end try
APPLESCRIPT
)"
fi
if [[ -z "$ICON" || ! -f "$ICON" ]]; then echo "A valid PNG icon is required."; exit 1; fi

mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
rm -rf "$ICONSET"; mkdir -p "$ICONSET"
make_icon() { sips -s format png -z "$2" "$2" "$ICON" --out "$ICONSET/$1" >/dev/null; }
make_icon icon_16x16.png 16
make_icon icon_16x16@2x.png 32
make_icon icon_32x32.png 32
make_icon icon_32x32@2x.png 64
make_icon icon_128x128.png 128
make_icon icon_128x128@2x.png 256
make_icon icon_256x256.png 256
make_icon icon_256x256@2x.png 512
make_icon icon_512x512.png 512
make_icon icon_512x512@2x.png 1024
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
cp "$ICON" "$APP/Contents/Resources/SentinelTraceIcon.png"

ARCH="$(uname -m)"
swiftc -swift-version 5 -parse-as-library -O -target "$ARCH-apple-macos13.0" \
  -framework AppKit -framework SwiftUI -framework WebKit -framework Combine \
  "$ROOT/macos/SentinelTraceApp.swift" -o "$APP/Contents/MacOS/SentinelTrace"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>SentinelTrace</string>
<key>CFBundleIdentifier</key><string>com.srisivakrishnamalladi.sentineltrace</string>
<key>CFBundleName</key><string>Sentinel Trace</string>
<key>CFBundleDisplayName</key><string>Sentinel Trace</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>CFBundleShortVersionString</key><string>1.0.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSApplicationCategoryType</key><string>public.app-category.developer-tools</string>
<key>NSHighResolutionCapable</key><true/>
<key>SentinelTraceProjectRoot</key><string>$ROOT</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
chmod +x "$APP/Contents/MacOS/SentinelTrace"
codesign --force --deep --sign - "$APP" >/dev/null
echo "Built: $APP"
echo "Drag the app into /Applications to keep it."
open "$APP"
