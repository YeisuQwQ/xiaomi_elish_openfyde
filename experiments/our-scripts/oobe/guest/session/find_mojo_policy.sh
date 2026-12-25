export PATH=/usr/bin:/bin:/usr/sbin:/sbin
find /etc/mojo /usr/share/mojo /run/mojo -name "*policy*" 2>/dev/null | head -n 10
ls -la /etc/mojo/service_manager/ 2>/dev/null | head -n 15
head -n 25 /etc/mojo/service_manager/service_manager_policy.json 2>/dev/null
grep -o '"user": "[^"]*"' /etc/mojo/service_manager/service_manager_policy.json 2>/dev/null | sort -u | head -n 20
