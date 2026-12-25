from pathlib import Path
import subprocess as s, os, struct

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
# Disable PTR_AUTH so kernel never enables PAC in SCTLR_EL1
s.run(scfg + ['--disable', 'ARM64_PTR_AUTH', '--disable', 'ARM64_PTR_AUTH_KERNEL', '--disable', 'INITRAMFS_FORCE'], cwd=SRC, env=env, check=True)
cmdline = 'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect'
s.run(scfg + ['--enable', 'CMDLINE_FORCE', '--set-str', 'CMDLINE', cmdline], cwd=SRC, env=env, check=True)

# Clear embedded initramfs so kernel mounts real root /dev/sda36 directly and runs /sbin/init (with empty embedded initramfs there is no /init, so kernel mounts root and execs /sbin/init natively!)
# Check default empty initramfs via default_cpio_list:
s.run(scfg + ['--set-str', 'INITRAMFS_SOURCE', str(SRC/'usr/default_cpio_list')], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
cfg = (SRC/'.config').read_text()
print('CFG check:', [l for l in cfg.splitlines() if 'ARM64_PTR_AUTH' in l or 'CMDLINE_FORCE' in l or 'INITRAMFS_SOURCE' in l or l.startswith('CONFIG_CMDLINE=')])

# Write PAC user-space emulator into traps.c (insert before do_el0_undef and hook in do_el0_undef before RCpc/MRS!)
pac_emu_c = r'''
static int try_emulate_pac_user(struct pt_regs *regs, u32 insn)
{
	if (!user_mode(regs) || compat_user_mode(regs))
		return 0;

	/* HINT-space PAC instructions (PACIA/AUTIA *1716, PACIASP, AUTIASP, etc.):
	 * 0xd50320xx - 0xd50323ff with CRm == 0xa (0x2a in byte encoding) */
	if ((insn & 0xfffff800u) == 0xd5032000) {
		u32 crm = (insn >> 8) & 0xf;
		u32 op = (insn >> 5) & 0x7;
		/* Only emulate PAC/AUT hints (crm=0xa, op=0..7); others are real NOPs */
		if (crm == 0xa) {
			arm64_skip_faulting_instruction(regs, 4);
			return 1;
		}
		return 0;
	}

	/* 2-source pointer auth instructions: 0xdac10000..0xdac11fff */
	if ((insn & 0xfffff000u) == 0xdac10000) {
		u32 rd = insn & 0x1f;
		u32 rn = (insn >> 5) & 0x1f;
		/* pacia/autia/pacib/autib operate on pointer in Rn (Xn|SP):
		 * With software emulation and no hardware signing keys, strip PAC extension bits
		 * (bits 55:48 and bit 63) just like XPACI so addresses remain canonical & valid. */
		u64 val = regs->regs[rn];
		if (rn == 31 && (insn & 0xfc) != 0xe0) {
			/* SP used as operand in pointer auth ops is SP (64-bit) */
			val = regs->sp;
		}
		/* Strip address pointer extension: keep bits 0..47, sign/keep bit 55 & 63 cleared like TTBR0 canonical low address */
		val &= 0x000000ffffffffffULL;
		if (rd != 31)
			regs->regs[rd] = val;
		arm64_skip_faulting_instruction(regs, 4);
		return 1;
	}

	/* retaa / retab : branch to LR (x30) */
	if (insn == 0xd65f0bffu || insn == 0xd65f0fffu) {
		regs->pc = regs->regs[30];
		return 1;
	}

	/* braa / brab / braaz / brabz / blraa / blrab:
	 * Encoding: 1101011001111111000 0 0 0 Rm 0000 00 00 Rn? Match exact mask for BRAA group: 0xfefff800 == 0xd71f0800 */
	if ((insn & 0xfefff800u) == 0xd71f0800u || (insn & 0xfefff800u) == 0xd73f0800u) {
		u32 rn = (insn >> 5) & 0x1f;
		u32 rm = (insn >> 16) & 0x1f;
		u64 target = regs->regs[rn];
		/* For BLR variants (bit21? link bit is in bits[20:15] mask 0xfe000000 distinguishes D71F vs D73F): D73F is BLRAA -> set x30 = pc+4 */
		if ((insn & 0xff000000u) == 0xd7000000u && (insn & 0x00200000u)) {
			/* Check exact link bit from op2[2] below */
		}
		/* Safer decode: BRAA x0,x1 = 0xd71f0800, BLRAA x0,x1 = 0xd73f0800 -> mask 0xffe00800 vs bit21! */
		if (insn & 0x00200000u) {
			/* if bit21=1 -> BLR: link register x30 gets return address (current pc + 4)
			   Let's verify: BRAA = 0xd71f0800 (bit21 = 0 because 0xd71f = 1101 0111 0001 1111 -> bit21 is 0? 0x200000 bit: 0xd71f & 0x20 = 0x20 -> bit21 of word is (0xd71f0800 >> 21)&1 = 0x6b8 & 1 = 0! BLRAA = 0xd73f0800 -> (0xd73f0800>>21)&1 = 1 */
			regs->regs[30] = regs->pc + 4;
		}
		regs->pc = target & 0x0000ffffffffffffULL;
		return 1;
	}

	/* RETAA xn forms or additional pointer auth instructions? Handle unknown in generic undef handler if not matched. */
	return 0;
}
'''

traps_c = SRC/'arch/arm64/kernel/traps.c'
tt = traps_c.read_text()
if 'try_emulate_pac_user' not in tt:
    a = 'void do_el0_undef(struct pt_regs *regs, unsigned long esr)'
    assert a in tt, 'do_el0_undef anchor missing'
    tt = tt.replace(a, pac_emu_c + '\n' + a, 1)
    # Call try_emulate_pac_user FIRST inside do_el0_undef before RCpc:
    # Find body start of do_el0_undef:
    i = tt.index(a)
    j = tt.index('{', i)
    tt = tt[:j+1] + '\n\tif (try_emulate_pac_user(regs, (u32)(esr & 0xffffff))) {\n\t\t/* esr EL0 undef does not carry instruction word in low bits on all ARM versions; read from userspace */\n\t}\n' + tt[j+1:]
    # Actually safer: read instruction word via get_user(regs->pc) directly inside try_emulate_pac_user rather than trusting esr low bits!
    # Update function signature to take regs and read insn via get_user
    tt = tt.replace('static int try_emulate_pac_user(struct pt_regs *regs, u32 insn)\n{\n\tif (!user_mode(regs) || compat_user_mode(regs))\n\t\treturn 0;',
                    'static int try_emulate_pac_user(struct pt_regs *regs, u32 unused_esr)\n{\n\tu32 insn = 0;\n\tif (!user_mode(regs) || compat_user_mode(regs))\n\t\treturn 0;\n\tif (copy_from_user(&insn, (const void __user *)(unsigned long)regs->pc, 4))\n\t\treturn 0;')
    # Remove empty body wrapper comment block
    tt = tt.replace('\tif (try_emulate_pac_user(regs, (u32)(esr & 0xffffff))) {\n\t\t/* esr EL0 undef does not carry instruction word in low bits on all ARM versions; read from userspace */\n\t}',
                    '\tif (try_emulate_pac_user(regs, (u32)esr))\n\t\treturn;')
    traps_c.write_text(tt)
    print('Installed PAC software emulator into traps.c and hooked into do_el0_undef')

# Ensure embedded __elish_dtb is copied into writable x21 (already fixed in head.S earlier - verify!)
hs = SRC/'arch/arm64/kernel/head.S'
ht = hs.read_text()
assert 'str\tx8, [x6], #8' in ht, 'head.S copy loop missing!'

# Clean usr/initramfs_data.o to embed default empty cpio (so no /init inside initramfs -> kernel mounts real root /dev/sda36!)
for p in [SRC/'usr/initramfs_data.o', SRC/'usr/built-in.a', SRC/'usr/initramfs_inc_data', SRC/'usr/.initramfs_inc_data.cmd', SRC/'usr/.initramfs_data.o.cmd']:
    if p.exists(): p.unlink()

# Restore standard initramfs_data.S (just section data; linker script INIT_RAM_FS defines __initramfs_start, check how __initramfs_size is computed by kernel when BTF off? Earlier linker script didn't define __initramfs_size! Use our working .S with __initramfs_size defined via end-start labels)
(SRC/'usr/initramfs_data.S').write_text('\n'.join([
    '.section .init.ramfs,"a"',
    '.balign 4',
    '__initramfs_start:',
    '.incbin "usr/initramfs_inc_data"',
    '.balign 4',
    '__initramfs_end:',
    '.section .init.data,"aw"',
    '.balign 8',
    '.globl __initramfs_size',
    '__initramfs_size:',
    '.quad __initramfs_end - __initramfs_start',
    '.section .note.GNU-stack,"",%progbits',
    '',
]))

with open('/home/yeisu/k738-pac-build.log', 'w') as lg:
    r = s.run(args := ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=1800)
print('PAC-emulator kernel build rc:', r.returncode)
if r.returncode != 0:
    lines = Path('/home/yeisu/k738-pac-build.log').read_text().splitlines()
    print('\n'.join([l for l in lines if 'error' in l.lower()][:20]))
    print('Tail:', '\n'.join(lines[-15:]))
    raise SystemExit(1)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
print('New Image size:', len(kimg), 'magic:', kimg[56:60], 'has embedded csot dtb?', Path('/home/yeisu/hybrid-738-final.dtb').read_bytes() in kimg)
assert kimg[56:60] == b'ARMd'

# Pack with exact good v3 header template
d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline_b = cmdline.encode() + b'\x00'
hdr[44:] = cmdline_b + b'\x00' * (1536 - len(cmdline_b))
ramdisk = good[43118592:43118592+515650]  # external ramdisk ignored due to INITRAMFS_FORCE=y + embedded default empty cpio
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = d/'fydeos-7.3.8-PACFIX-DISK-BOOT.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed PAC-fixed physical disk boot image:', out_p, out_p.stat().st_size)
