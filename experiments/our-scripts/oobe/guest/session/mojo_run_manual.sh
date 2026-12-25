export PATH=/usr/bin:/bin:/usr/sbin:/sbin
timeout 3 /usr/bin/mojo_service_manager 2>&1 | head -n 20
echo "--- minijail way ---"
mkdir -p /run/mojo
chown mojo-service-manager:mojo-service-manager /run/mojo 2>/dev/null || chmod 777 /run/mojo
timeout 3 minijail0 --config /usr/share/minijail/mojo_service_manager.conf -- /usr/bin/mojo_service_manager 2>&1 | head -n 15
