#!/bin/zsh

set -euo pipefail

project_root=${0:A:h:h}
cd "$project_root"

swift test
swift build -c release -Xswiftc -strict-concurrency=complete -Xswiftc -warnings-as-errors

# Published catalog captures bind the exact bytes of this file. Reformat it in the
# change that recaptures them, then remove this exception.
capture_bound_source="Sources/DesignOSApple/Components/DesignOSAppTextFieldModifier.swift"
[[ -f "$capture_bound_source" ]]
find Sources Tests -name '*.swift' ! -path "$capture_bound_source" -print0 \
  | xargs -0 swift format lint --strict
swift format lint "$capture_bound_source"

print -- "Swift package tests, strict release build, and format passed."
