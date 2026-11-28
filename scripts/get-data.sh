#!/usr/bin/env bash
# Downloads and unzips the Sleep-Accel dataset (Walch et al. 2019, PhysioNet, open access, ODC-By 1.0).
# ~550 MB download, ~2.2 GB unzipped, into backend/pipeline/raw/ (gitignored). Safe to re-run: resumes or skips.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAW="$ROOT/backend/pipeline/raw"
ZIP="$RAW/sleep-accel-1.0.0.zip"
URL="https://physionet.org/content/sleep-accel/get-zip/1.0.0/"
EXPECTED_BYTES=576850847

mkdir -p "$RAW"
size() { wc -c <"$1" | tr -d ' '; }

if [ -f "$ZIP" ] && [ "$(size "$ZIP")" -eq "$EXPECTED_BYTES" ]; then
  echo "Zip already downloaded."
else
  echo "Downloading Sleep-Accel (~550 MB)..."
  curl -L --fail --retry 3 -C - -o "$ZIP" "$URL"
fi

actual=$(size "$ZIP")
[ "$actual" -eq "$EXPECTED_BYTES" ] || { echo "Size mismatch: got $actual bytes, expected $EXPECTED_BYTES. Re-run to resume."; exit 1; }

echo "Unzipping into backend/pipeline/raw/ ..."
python -I -c "import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$ZIP" "$RAW"
echo "Done. Top-level contents:"
ls "$RAW"
