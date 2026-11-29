#!/bin/bash
# Download the NRC Words of Warmth (WoW) lexicon into data/lexicons/ (gitignored: its terms of use forbid
# redistribution, so every teammate downloads it). Free for non-commercial research; cite Mohammad (ACL 2025).
# Home page and terms: https://www.saifmohammad.com/WebPages/warmth.html
# If the download is refused (the site blocks some clients), download the zip in a browser from the home page
# and unzip it into data/lexicons/.
#   bash scripts/download_lexicons.sh
set -euo pipefail
cd "$(dirname "$0")/.."
dest=data/lexicons
[[ -f $dest/NRC-WCST-Lexicon-v1.0/OneFilePerDimension/warmth-NRC-WCST-Lexicon-v1.0.txt ]] && { echo "already there"; exit 0; }
mkdir -p "$dest"
tmp=$(mktemp -d)
curl -fsSL -A "Mozilla/5.0" -o "$tmp/wow.zip" https://www.saifmohammad.com/WebDocs/Lexicons/NRC-WCST-Lexicon-v1.0.zip
unzip -q "$tmp/wow.zip" -d "$dest"
rm -rf "$tmp"
ls "$dest/NRC-WCST-Lexicon-v1.0"
