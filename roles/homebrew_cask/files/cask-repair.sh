#!/bin/bash
set -euo pipefail

caskroom_root="$1"
cask="$2"
caskroom="$caskroom_root/${cask##*/}"

[ -d "$caskroom" ] || exit 0
# resolve alias (e.g. google-cloud-sdk -> gcloud-cli) so find descends into the real Caskroom dir
caskroom=$(cd -P "$caskroom" && pwd)

# brew treats a Caskroom without a version dir as not installed; --force overwrites leftover apps, but never binaries that are not symlinks into the Caskroom
if ! find "$caskroom" -mindepth 1 -maxdepth 1 ! -name '.*' | grep -q .; then
  artifact_targets=$(brew info --json=v2 --cask "$cask" | python3 -c '
import json, sys
for artifact in json.load(sys.stdin)["casks"][0]["artifacts"]:
    if "target" in artifact and ("binary" in artifact or "command_wrapper" in artifact):
        print(artifact["target"])
')
  while IFS= read -r target; do
    if [ -n "$target" ] && [ -e "$target" ] && [ ! -L "$target" ]; then
      backup="$target.bak.$(date +%Y%m%d%H%M%S)"
      mv "$target" "$backup"
      echo "MOVED $target -> $backup"
    fi
  done <<< "$artifact_targets"
  brew install --cask --force "$cask"
  echo REPAIRED
elif find "$caskroom" -type l ! -exec test -e {} \; -print | grep -q .; then
  brew reinstall --cask "$cask"
  echo REPAIRED
fi
