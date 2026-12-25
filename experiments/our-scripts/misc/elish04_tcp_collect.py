import socket
import threading
import time
from pathlib import Path

OUT = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\stream')
OUT.mkdir(parents=True, exist_ok=True)
FLAG = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\reboot.flag')


def handle(conn, addr):
    try:
        conn.settimeout(6)
        buf = b''
        while True:
            try:
                d = conn.recv(65536)
            except socket.timeout:
                break
            if not d:
                break
            buf += d
        hdr_end = buf.find(b'\r\n\r\n')
        payload = buf[hdr_end + 4:] if hdr_end >= 0 else buf
        stamp = time.strftime('%H%M%S') + f'_{int(time.time()*10)%10}'
        fpath = OUT / f'bundle_{stamp}.txt'
        fpath.write_bytes(payload)
        (OUT / 'latest.txt').write_bytes(payload)
        if FLAG.exists():
            try:
                FLAG.unlink()
                conn.sendall(b'REBOOT_FB\n')
                print(f'SENT REBOOT_FB COMMAND to {addr} after saving {len(payload)} bytes', flush=True)
            except Exception as e:
                print('send reboot err', e, flush=True)
        else:
            print(f'GOT {len(payload)} bytes from {addr} saved {fpath.name}', flush=True)
    except Exception as e:
        print('handle err', e, flush=True)
    finally:
        try:
            conn.close()
        except Exception:
            pass


def main():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('0.0.0.0', 9000))
    s.listen(16)
    print('Listening on 0.0.0.0:9000 with reboot.flag remote control support...', flush=True)
    while True:
        c, a = s.accept()
        threading.Thread(target=handle, args=(c, a), daemon=True).start()


if __name__ == '__main__':
    main()
