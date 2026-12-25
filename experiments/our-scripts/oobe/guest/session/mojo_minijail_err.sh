export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls -la /usr/share/minijail/mojo_service_manager.conf /usr/share/policy/mojo_service_manager.policy
# Run minijail with -e trace or capture stderr without pipe head
minijail0 --config /usr/share/minijail/mojo_service_manager.conf -- /usr/bin/mojo_service_manager 2>/tmp/mojo-err.txt &
MP=$!
sleep 2
cat /tmp/mojo-err.txt | tail -n 15
ps -p $MP -o pid,args 2>/dev/null || echo "process died"
ls -la /run/mojo/ 2>/dev/null
