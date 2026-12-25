import subprocess, time
fb = r"platform-tools\fastboot.exe"
for i in range(400):
    o = subprocess.run([fb, "devices", "-l"], capture_output=True, text=True).stdout
    if "YOUR_SERIAL" in o and "fastboot" in o:
        open(r"E:\AI2\tmp\fb_ready_for_modufs.flag", "w").write("ok")
        break
    time.sleep(3)
