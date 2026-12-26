#!/bin/zsh
# Set DESIGN_OS_APPLE_SIMULATOR to choose the simulators; see scripts/select-simulator.py --help.

set -euo pipefail

project_root=${0:A:h:h}
if [[ "${DESIGN_OS_APPLE_GALLERY_LOCKED:-0}" != 1 ]]; then
  command -v lockf >/dev/null || {
    print -u2 -- "E_GALLERY_TOOL: missing 'lockf'"
    exit 1
  }
  lock_file="${TMPDIR:-/tmp}/design-os-apple-gallery.lock"
  exec lockf -k -t 300 "$lock_file" \
    env DESIGN_OS_APPLE_GALLERY_LOCKED=1 "$0" "$@"
fi

gallery_root="$project_root/Examples/DesignOSAppleGallery"
temporary_root=$(mktemp -d "${TMPDIR:-/tmp}/design-os-apple-gallery.XXXXXX")
temporary_project_root="$temporary_root/design-os-apple/Examples/DesignOSAppleGallery"

cleanup() {
  if [[ "$temporary_root" == "${TMPDIR:-/tmp}/design-os-apple-gallery."* && -d "$temporary_root" ]]; then
    find "$temporary_root" -depth ! -path "$temporary_root" -delete
    rmdir "$temporary_root"
  fi
}
trap cleanup EXIT

for command in xcodegen xcodebuild xcrun python3 ditto; do
  command -v "$command" >/dev/null || {
    print -u2 -- "E_GALLERY_TOOL: missing '$command'"
    exit 1
  }
done

simulator_id_for() {
  local family=$1
  "$project_root/scripts/select-simulator.py" "$family" --runtime oldest || {
    print -u2 -- "E_GALLERY_SIMULATOR: cannot choose an $family simulator"
    exit 1
  }
}
iphone_id=$(simulator_id_for iPhone)
ipad_id=$(simulator_id_for iPad)

mkdir -p "${temporary_project_root:h}"
ditto --noqtn --norsrc "$gallery_root" "$temporary_project_root"
xcodegen generate --quiet \
  --spec "$temporary_project_root/project.yml" \
  --project "$temporary_project_root"

generated_project="$temporary_project_root/DesignOSAppleGallery.xcodeproj"
for relative_file in \
  project.pbxproj \
  project.xcworkspace/contents.xcworkspacedata \
  xcshareddata/xcschemes/DesignOSAppleGallery-iOS.xcscheme \
  xcshareddata/xcschemes/DesignOSAppleGallery-macOS.xcscheme \
  xcshareddata/xcschemes/TocChienDogfoodPilot-iOS.xcscheme \
  xcshareddata/xcschemes/TocChienDogfoodPilot-macOS.xcscheme; do
  if ! cmp -s \
    "$gallery_root/DesignOSAppleGallery.xcodeproj/$relative_file" \
    "$generated_project/$relative_file"; then
    print -u2 -- "E_GALLERY_PROJECT_DRIFT: $relative_file"
    print -u2 -- "XcodeGen $(xcodegen --version | sed 's/^Version: //') wrote a different file. CONTRIBUTING.md names the version this project uses."
    exit 1
  fi
done

# Optional result bundles keep failing UI-test attachments diagnosable outside -quiet output.
results_dir="${DESIGN_OS_APPLE_GALLERY_RESULTS_DIR:-}"
result_bundle_for() {
  if [[ -n "$results_dir" ]]; then
    mkdir -p "$results_dir"
    print -- -resultBundlePath "$results_dir/$1.xcresult"
  fi
}

cd "$project_root"
xcodebuild build \
  -project Examples/DesignOSAppleGallery/DesignOSAppleGallery.xcodeproj \
  -scheme DesignOSAppleGallery-iOS \
  -destination 'generic/platform=iOS' \
  -derivedDataPath "$temporary_root/DerivedData-iOS" \
  CODE_SIGNING_ALLOWED=NO \
  -quiet

ios_test_selection=(
  -only-testing:DesignOSAppleGalleryUITests/DesignOSAppleGalleryUITests/testDefaultLaunchShowsCatalogWithoutDebugText
  -only-testing:DesignOSAppleGalleryUITests/DesignOSAppleGalleryLocalDemoUITests
)
for simulator_id in "$iphone_id" "$ipad_id"; do
  # Complete the selected simulator boot before launch/AX work. Keep observations
  # on failures without claiming that serial workers eliminate launch failures.
  diagnostic_root="${results_dir:-$temporary_root}"
  mkdir -p "$diagnostic_root"
  {
    date -u '+%Y-%m-%dT%H:%M:%SZ'
    uptime
    vm_stat
    xcrun simctl list devices booted --json
    python3 - "$simulator_id" <<'BOOTPY'
import subprocess, sys, time
started = time.monotonic()
try:
    subprocess.run(['xcrun', 'simctl', 'bootstatus', sys.argv[1], '-b'], check=True, timeout=180)
finally:
    print(f'simulator_boot_observation_elapsed={time.monotonic() - started:.3f}', flush=True)
BOOTPY
    xcrun simctl list devices booted --json
  } 2>&1 | tee "$diagnostic_root/simulator-readiness-$simulator_id.txt"
  xcodebuild test \
    -project Examples/DesignOSAppleGallery/DesignOSAppleGallery.xcodeproj \
    -scheme DesignOSAppleGallery-iOS \
    -destination "id=$simulator_id" \
    -parallel-testing-enabled NO -maximum-concurrent-test-simulator-destinations 1 \
    -derivedDataPath "$temporary_root/DerivedData-$simulator_id" \
    "${ios_test_selection[@]}" \
    ${(z)$(result_bundle_for "ios-$simulator_id")} \
    CODE_SIGNING_ALLOWED=NO \
    -quiet
done

macos_test_selection=(
  -only-testing:DesignOSAppleGalleryRendererTests
  -only-testing:DesignOSAppleGalleryMacOSUITests/DesignOSAppleGalleryLocalDemoMacOSUITests
)
xcodebuild test \
  -project Examples/DesignOSAppleGallery/DesignOSAppleGallery.xcodeproj \
  -scheme DesignOSAppleGallery-macOS \
  -destination 'platform=macOS' -parallel-testing-enabled NO \
  -derivedDataPath "$temporary_root/DerivedData" \
  "${macos_test_selection[@]}" \
  ${(z)$(result_bundle_for macos)} \
  CODE_SIGNING_ALLOWED=YES \
  CODE_SIGN_STYLE=Manual \
  CODE_SIGN_IDENTITY=- \
  -quiet

print -- "Gallery project drift, iOS/iPadOS local-demo behavior, and macOS renderer/local-demo checks passed."
