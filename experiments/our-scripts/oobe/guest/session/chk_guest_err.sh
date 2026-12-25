export PATH=/usr/bin:/bin:/usr/sbin:/sbin
grep -iE "guest|cryptohome|login|session" /var/log/ui/ui.LATEST | grep -iE "fail|error|deny|refus|abort|cannot|unable|busy|not " | grep -vE "Method call|interface:|signature:|member:|Attestation|Carrier|Rmad|Tpm|Bluetooth|api keys" | tail -n 40
