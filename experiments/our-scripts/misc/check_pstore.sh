#!/bin/bash
CFG=/home/yeisu/chromaos-port/xiaomi-elish-linux/build/linux-src/.config
echo "=== pstore/ramoops ==="
grep -iE "CONFIG_PSTORE|CONFIG_RAMOOPS" "$CFG"
echo "=== watchdog ==="
grep -iE "CONFIG_WATCHDOG|CONFIG_QCOM_WDT|CONFIG_PM8916_WATCHDOG|CONFIG_QCOM_PON" "$CFG" | grep -v "^# "
echo "=== panic/reboot behavior ==="
grep -iE "CONFIG_PANIC_ON_OOPS|CONFIG_BOOTPARAM_HARD|CONFIG_PSTORE_CONSOLE|CONFIG_PSTORE_PMSG" "$CFG"
