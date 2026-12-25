static int try_emulate_rcpc_load(struct pt_regs *regs, u32 insn)
{
	unsigned int rn, rd, size = 0, is_sign = 0, is_store = 0, is_64 = 0, has_imm = 0;
	long imm9 = 0;
	unsigned long addr;
	u64 val = 0;
	static const struct { u32 mask, val; unsigned int sz, sg, st, im, is64; } tbl[] = {
		{ 0xfffffc00u, 0xf8bfc000u, 8, 0, 0, 0, 1 },
		{ 0xfffffc00u, 0xb8bfc000u, 4, 0, 0, 0, 0 },
		{ 0xfffffc00u, 0x38bfc000u, 1, 0, 0, 0, 0 },
		{ 0xfffffc00u, 0x78bfc000u, 2, 0, 0, 0, 0 },
		{ 0xffe00c00u, 0x19400000u, 1, 0, 0, 1, 0 },
		{ 0xffe00c00u, 0x59400000u, 2, 0, 0, 1, 0 },
		{ 0xffe00c00u, 0x99400000u, 4, 0, 0, 1, 0 },
		{ 0xffe00c00u, 0xd9400000u, 8, 0, 0, 1, 1 },
		{ 0xffe00c00u, 0x19c00000u, 1, 1, 0, 1, 0 },
		{ 0xffe00c00u, 0x59c00000u, 2, 1, 0, 1, 0 },
		{ 0xffe00c00u, 0x99800000u, 4, 1, 0, 1, 1 },
		{ 0xffe00c00u, 0x19800000u, 1, 1, 0, 1, 1 },
		{ 0xffe00c00u, 0x59800000u, 2, 1, 0, 1, 1 },
		{ 0xffe00c00u, 0x99000000u, 4, 0, 1, 1, 0 },
		{ 0xffe00c00u, 0xd9000000u, 8, 0, 1, 1, 1 },
		{ 0xffe00c00u, 0x19000000u, 1, 0, 1, 1, 0 },
		{ 0xffe00c00u, 0x59000000u, 2, 0, 1, 1, 0 },
	};
	int i, found = 0;

	if (!user_mode(regs) || compat_user_mode(regs))
		return 0;
	for (i = 0; i < (int)ARRAY_SIZE(tbl); i++) {
		if ((insn & tbl[i].mask) == tbl[i].val) {
			size = tbl[i].sz;
			is_sign = tbl[i].sg;
			is_store = tbl[i].st;
			has_imm = tbl[i].im;
			is_64 = tbl[i].is64;
			found = 1;
			break;
		}
	}
	if (!found)
		return 0;

	rd = insn & 0x1f;
	rn = (insn >> 5) & 0x1f;
	imm9 = (insn >> 12) & 0x1ff;
	if (imm9 & 0x100)
		imm9 -= 0x200;

	addr = regs->regs[rn];
	if (has_imm)
		addr += imm9;
	addr = untagged_addr(addr);

	if (is_store) {
		val = regs->regs[rd];
		if (!is_64 && size == 4)
			val &= 0xffffffffULL;
		if (size == 1) {
			unsigned char b0 = (unsigned char)(val & 0xff);
			if (put_user(b0, (unsigned char __user *)addr))
				return 0;
		} else {
			if (copy_to_user((void __user *)addr, &val, size))
				return 0;
		}
		smp_wmb();
		arm64_skip_faulting_instruction(regs, 4);
		return 1;
	}

	if (size == 1) {
		unsigned char b0;
		if (get_user(b0, (unsigned char __user *)addr))
			return 0;
		val = b0;
	} else {
		unsigned char tmp[8];
		if (copy_from_user(tmp, (const void __user *)addr, size))
			return 0;
		memcpy(&val, tmp, size);
	}
	smp_rmb();

	if (is_sign) {
		if (size == 1) val = (u64)(long)(s8)val;
		else if (size == 2) val = (u64)(long)(s16)val;
		else if (size == 4) val = (u64)(long)(s32)val;
	}
	if (!is_64)
		val &= 0xffffffffULL;
	if (rd != 31)
		regs->regs[rd] = val;

	arm64_skip_faulting_instruction(regs, 4);
	return 1;
}
