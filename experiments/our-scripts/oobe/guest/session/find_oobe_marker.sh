export PATH=/usr/bin:/bin:/usr/sbin:/sbin
grep -a -o -E "/[a-zA-Z0-9_.-]+/\.oobe_completed|\.oobe_completed" /sbin/session_manager /opt/google/chrome/chrome 2>/dev/null | sort -u
grep -a -o -E "/mnt/[a-zA-Z0-9_./-]{2,60}|/[a-z]+/[a-zA-Z0-9_./-]*oobe[a-zA-Z0-9_./-]*" /sbin/session_manager | sort -u | head -n 30
