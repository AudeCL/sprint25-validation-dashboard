#!/bin/zsh
# Extract the Sprint 25 ADO query, rebuild the dashboard, and redeploy to GitHub Pages.
# Run by launchd every 2 hours (~/Library/LaunchAgents/com.audecl.sprint25-dashboard.plist).
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/bin:/bin"
cd "${0:A:h}"

echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="
git pull --ff-only --quiet
python3 fetch_ado_query.py
python3 build_validation_readiness_html.py

if git diff --quiet -- index.html Sprint_Validation_Readiness.html; then
  echo "No changes to publish."
  exit 0
fi
git add index.html Sprint_Validation_Readiness.html
git commit --quiet -m "Auto-refresh Sprint 25 dashboard from ADO ($(date '+%b %-d %Y, %-I:%M %p'))"
git push --quiet origin main
echo "Published."
