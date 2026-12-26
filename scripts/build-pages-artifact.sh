#!/usr/bin/env bash
set -euo pipefail
output="${1:-_site}"
case "$output" in ""|/|.) echo "Refusing unsafe artifact path: $output" >&2; exit 1 ;; esac
rm -rf "$output"
mkdir -p "$output"
cp index.html compare.html shortlist.html homefinder.html ethnicity.html dossier.html suite-shell.css suite-shell.js compare.js favicon.svg preview.svg robots.txt _headers "$output/"
cp -R ethnicity-assets "$output/"
cp -R data "$output/"
printf '' > "$output/.nojekyll"
for forbidden in tests scripts .github README.md LICENSE CONTRIBUTING.md SECURITY.md package.json package-lock.json playwright.config.js CLAUDE.md pipeline config docs; do
  if [ -e "$output/$forbidden" ]; then
    echo "Forbidden path in Pages artifact: $forbidden" >&2
    exit 1
  fi
done
