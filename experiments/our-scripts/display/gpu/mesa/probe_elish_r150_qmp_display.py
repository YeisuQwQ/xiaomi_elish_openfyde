import json
import os
import socket
import stat
import subprocess
import tempfile
import time
from pathlib import Path


LAB = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab')
PREFIX = LAB / 'qemu-local'


def reply(stream, request_id):
    while True:
        data = stream.readline()
        if not data:
            raise RuntimeError('QMP disconnected')
        message = json.loads(data)
        if message.get('id') == request_id:
            if 'error' in message:
                raise RuntimeError(message['error'])
            return message['return']


def command(stream, request_id, name, **args):
    request = {'id': request_id, 'execute': name}
    if args:
        request['arguments'] = args
    stream.write(json.dumps(request).encode('ascii') + b'\n')
    return reply(stream, request_id)


def connect(process, path):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'QEMU stopped: {process.returncode}')
        try:
            info = path.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
                raise RuntimeError(f'Unexpected QMP endpoint: {path}')
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                sock.settimeout(8)
                sock.connect(str(path))
                return sock
            except OSError:
                sock.close()
        except FileNotFoundError:
            pass
        time.sleep(0.1)
    raise TimeoutError('No private QMP endpoint')


def main():
    qemu = PREFIX / 'usr/bin/qemu-system-aarch64'
    lib = PREFIX / 'usr/lib/x86_64-linux-gnu'
    assert qemu.is_file() and LAB.resolve(strict=True) == LAB
    report = Path(tempfile.mkdtemp(prefix='display-qmp.', dir=LAB))
    print(f'Display transport report: {report}', flush=True)
    with tempfile.TemporaryDirectory(prefix='r150qmp-') as socket_dir:
        endpoint = Path(socket_dir) / 'qmp.sock'
        args = [str(qemu), '-L', str(PREFIX / 'usr/share/qemu'), '-machine', 'virt,gic-version=3',
                '-accel', 'tcg', '-cpu', 'cortex-a76', '-m', '256', '-S', '-nodefaults',
                '-no-user-config', '-nic', 'none', '-display', 'none', '-serial', 'none', '-monitor', 'none',
                '-qmp', f'unix:{endpoint},server=on,wait=off', '-device', 'virtio-gpu-pci,id=lab-gpu',
                '-device', 'virtio-keyboard-pci,id=lab-keyboard', '-device', 'virtio-tablet-pci,id=lab-tablet']
        env = {'PATH': '/usr/bin:/bin', 'HOME': str(report), 'LC_ALL': 'C',
               'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib / 'qemu')}
        with (report / 'qemu.log').open('xb') as log:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=report)
            try:
                with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as qmp:
                    greeting = json.loads(qmp.readline())
                    command(qmp, 1, 'qmp_capabilities')
                    available = {entry['name'] for entry in command(qmp, 2, 'query-commands')}
                    assert {'query-pci', 'screendump', 'input-send-event', 'quit'} <= available
                    pci = command(qmp, 3, 'query-pci')
                    got = {entry.get('qdev_id') for bus in pci for entry in bus['devices']}
                    assert {'lab-gpu', 'lab-keyboard', 'lab-tablet'} <= got
                    image = report / 'uninitialized-scanout.ppm'
                    command(qmp, 4, 'screendump', filename=str(image))
                    with image.open('rb') as stream:
                        assert stream.readline().strip() == b'P6'
                        dimensions = stream.readline().decode().strip()
                    state = command(qmp, 5, 'query-status')
                    command(qmp, 6, 'quit')
                assert proc.wait(timeout=10) == 0
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        result = {'qemu': greeting['QMP']['version'], 'devices': sorted(got - {None, ''}),
                  'resolution': dimensions, 'guest_running': state['running'], 'booted_guest': False,
                  'qmp_commands': sorted(available & {'input-send-event', 'screendump', 'query-pci'})}
        (report / 'transport.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
