#!/bin/bash
# Native dogfood verification. Requires macOS, Swift 6.2+, XcodeGen and simulators.
# Set DESIGN_OS_APPLE_SIMULATOR to choose the simulators; see scripts/select-simulator.py --help.
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
app="$root/Examples/CalorieCam"
destination=${CALORIECAM_DESTINATION:-all}
case "$destination" in
  all|iphone|ipad|macos) ;;
  *) echo "E_CALORIECAM_DESTINATION: expected all, iphone, ipad or macos" >&2; exit 1 ;;
esac
for tool in swift xcodegen xcodebuild xcrun python3; do
  command -v "$tool" >/dev/null || { echo "E_CALORIECAM_TOOL: missing $tool" >&2; exit 1; }
done
if [[ $(uname -s) != Darwin ]]; then
  echo "E_CALORIECAM_PLATFORM: native app verification requires macOS/Xcode" >&2
  exit 1
fi

results=${CALORIECAM_RESULTS_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/caloriecam-results.XXXXXX")}
mkdir -p "$results"
echo "CalorieCam results: $results"
xcodebuild -version | tee "$results/toolchain.txt"
swift --version | tee -a "$results/toolchain.txt"

# Use actual installed simulator identifiers. Missing devices are errors, not skips.
xcrun simctl list devices available --json > "$results/simulators.json"
case "$destination" in
  all) families=(iPhone iPad) ;;
  iphone) families=(iPhone) ;;
  ipad) families=(iPad) ;;
  macos) families=() ;;
esac
: > "$results/selected-simulators.txt"
for family in ${families[@]+"${families[@]}"}; do
  identifier=$("$root/scripts/select-simulator.py" "$family" --devices "$results/simulators.json") || {
    echo "E_CALORIECAM_SIMULATOR: cannot choose an $family" >&2
    exit 1
  }
  echo "$family $identifier" >> "$results/selected-simulators.txt"
done

swift test --package-path "$app/Core" --scratch-path "$results/CoreBuild"
xcodegen generate --spec "$app/project.yml" --project "$app"

status=0
# Simulator uses ad-hoc (Sign to Run Locally) signing without a developer identity:
# https://developer.apple.com/forums/thread/826882
# Keep Xcode's signing/entitlement step enabled so the real iOS Keychain can identify
# the app. Do not synthesize a Team ID, access group, profile or entitlements file.
while read -r family identifier; do
  # Complete the boot first: otherwise the first test launches the app on a machine that is
  # still loading the simulator, and its five-second waits run out.
  "$root/scripts/boot-simulator.py" "$identifier" 2>&1 | tee "$results/simulator-readiness-$family.txt"
  if xcodebuild test \
    -project "$app/CalorieCam.xcodeproj" \
    -scheme CalorieCam-iOS \
    -sdk iphonesimulator \
    -destination "id=$identifier" \
    -derivedDataPath "$results/DerivedData-$family" \
    -resultBundlePath "$results/$family.xcresult" \
    CODE_SIGNING_ALLOWED=YES \
    CODE_SIGN_STYLE=Manual \
    CODE_SIGN_IDENTITY=-; then
    echo "$family UI tests passed."
  else
    status=1
  fi
done < "$results/selected-simulators.txt"

if [[ "$destination" == all || "$destination" == macos ]]; then
  if xcodebuild test \
    -project "$app/CalorieCam.xcodeproj" \
    -scheme CalorieCam-macOS \
    -destination 'platform=macOS' \
    -derivedDataPath "$results/DerivedData-macOS" \
    -resultBundlePath "$results/macOS.xcresult" \
    CODE_SIGNING_ALLOWED=NO; then
    echo "macOS UI tests passed."
  else
    status=1
  fi

fi

# Export actual XCTest attachments for review without requiring Xcode on the viewer.
for bundle in "$results"/*.xcresult; do
  [[ -d "$bundle" ]] || continue
  name=$(basename "$bundle" .xcresult)
  mkdir -p "$results/screenshots-$name"
  if ! xcrun xcresulttool export attachments --path "$bundle" --output-path "$results/screenshots-$name"; then
    echo "Attachment export unavailable for $name; retain the original xcresult." >&2
  fi
done
if [[ $status -ne 0 ]]; then
  echo "E_CALORIECAM_TEST: one or more native destinations failed; inspect results." >&2
  exit "$status"
fi

echo "CalorieCam core and requested native destination ($destination) passed."
echo "Camera hardware, photo recognition, visual acceptance and Duo posture remain separate checks."
