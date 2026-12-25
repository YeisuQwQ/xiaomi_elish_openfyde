export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 10
curl -s --max-time 3 http://127.0.0.1:9229/json | grep -E 'title|url' | head -n 8
grep -n 'session_manager' /etc/init/ui.conf | head -n 5
