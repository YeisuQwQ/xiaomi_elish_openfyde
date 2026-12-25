set -euo pipefail
s=/mnt/elish-r150-build/r150/chrome/src
cd "$s"
grep -rn 'gr_context_type' gpu/config ui/gl components/viz/common 2>/dev/null | head -n 30 || true
