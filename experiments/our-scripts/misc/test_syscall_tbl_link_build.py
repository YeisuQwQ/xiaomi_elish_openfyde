from pathlib import Path
import subprocess as sp, os, shutil

src = Path('/tmp/public-build-test-738/linux-elish-7.3.8')
tools = src / 'arch/arm64/tools'
print('syscall files in arch/arm64/tools:', sorted(p.name for p in tools.glob('*syscall*')))
# If syscall_%.tbl expects arch/arm64/tools/syscall_64.tbl, why is file named syscall.tbl? Check Makefile.syscalls upstream
ms = (src/'arch/arm64/kernel/Makefile.syscalls').read_text()
print('Makefile.syscalls:', repr(ms))

# Check scripts/syscall.tbl vs arch/arm64/tools/syscall_64.tbl or scripts/Makefile.syscalls convention:
# In upstream 7.3, Makefile.syscalls sets `syscalltbl = $(srctree)/arch/arm64/tools/syscall_%.tbl` AND Makefile.asm-headers expects `$(syscalltbl)` target substitution stem!
# Look at Makefile.asm-headers line: `$(obj)/unistd_%.h: $(syscalltbl) ...` -> stem is `64` (from unistd_%.h)! So it looks for `syscall_64.tbl`!
# Where is syscall_64.tbl? Check tar:
if not (tools / 'syscall_64.tbl').exists():
    # Check scripts/syscall.tbl or symlink
    print('syscall_64.tbl missing in tar!')
    # Check upstream syscall_%.tbl in scripts/syscall.tbl or arch/arm64/include/uapi/asm/unistd.h
    # Try copying scripts/syscall.tbl -> arch/arm64/tools/syscall_64.tbl? No, check content of tools/syscall_32.tbl vs scripts/syscall.tbl!
    print('scripts/syscall.tbl head:', (src/'scripts/syscall.tbl').read_text()[:300])
    print('tools/syscall_32.tbl head:', (tools/'syscall_32.tbl').read_text()[:300])
