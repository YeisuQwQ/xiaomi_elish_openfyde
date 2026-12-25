import subprocess, time
fb = r"platform-tools\fastboot.exe"
for i in range(300):
    o = subprocess.run([fb, "devices", "-l"], capture_output=True, text=True).stdout
    if "YOUR_SERIAL" in o and "fastboot" in o:
        with open(r"E:\AI2\tmp\fb_detected.flag", "w") as f:
            f.write("fastboot")
        break
    time.sleep(3)
