#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/main_app/quran_advisor"
exec ./scripts/run_ui.sh
