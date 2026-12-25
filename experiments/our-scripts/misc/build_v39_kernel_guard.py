from pathlib import Path
import subprocess as s

W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
f = W/'kernel/reboot.c'
t = f.read_text(errors='replace')
if 'ELISH_NO_REBOOT_GUARD' not in t:
    old = '''SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
		void __user *, arg)
{'''
    new = '''SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
		void __user *, arg)
{
	/* ELISH_NO_REBOOT_GUARD: block all reboots except explicit "bootloader" command */
	{
		char rb_cmd[32] = {0};
		if (cmd == LINUX_REBOOT_CMD_RESTART2 && arg) {
			if (!copy_from_user(rb_cmd, arg, sizeof(rb_cmd) - 1)) {
				rb_cmd[sizeof(rb_cmd) - 1] = '\\0';
				if (!strncmp(rb_cmd, "bootloader", 10))
					goto allow_reboot;
			}
		}
		return 0;
	}
allow_reboot:'''
    assert old in t
    t = t.replace(old, new, 1)
    f.write_text(t)
    print('patched kernel/reboot.c with ELISH_NO_REBOOT_GUARD')
else:
    print('already patched')
