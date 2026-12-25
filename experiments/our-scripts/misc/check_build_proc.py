import subprocess
r = subprocess.run(['ps', '-eo', 'pid,etime,args'], capture_output=True, text=True).stdout
for l in r.splitlines():
    if any(k in l for k in ['clang', 'make', 'ld.lld', 'strip_debug_info', 'python3']) and 'grep' not in l:
        print(l[:200])
