/* SPDX-License-Identifier: GPL-2.0 */
.section .rodata
.balign 8
.global __elish_dtb
__elish_dtb:
.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"
.balign 8
.global __elish_dtb_end
__elish_dtb_end:
.section .note.GNU-stack,"",%progbits
