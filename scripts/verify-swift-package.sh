#!/bin/zsh

set -euo pipefail

project_root=${0:A:h:h}
cd "$project_root"

swift test
swift build -c release -Xswiftc -strict-concurrency=complete -Xswiftc -warnings-as-errors

# Published catalog captures bind the exact bytes of this file, so its known warnings
# stay until the images are captured again. Any other version of it is linted strictly.
strict_files=(Sources/**/*.swift(.N) Tests/**/*.swift(.N))
captured_file="Sources/DesignOSApple/Components/DesignOSAppTextFieldModifier.swift"
captured_sha256="d11a85d088a93b053c6c4e781a19bf50802dfaa01007938556b9f91a6c9c3659"
[[ -f "$captured_file" ]] || {
  print -u2 -- "E_FORMAT_EXCEPTION: $captured_file is gone; remove or update its exception in ${0:t}"
  exit 1
}
if [[ "$(shasum -a 256 "$captured_file")" == "$captured_sha256 "* ]]; then
  strict_files=(${strict_files:#$captured_file})
fi
swift format lint --strict "${strict_files[@]}"

print -- "Swift package tests, strict release build, and format passed."
