#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/phone_app"
exec ./scripts/run_phone_app.sh
