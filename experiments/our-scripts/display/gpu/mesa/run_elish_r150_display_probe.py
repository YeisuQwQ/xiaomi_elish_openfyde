import argparse
import gzip
import hashlib
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

from probe_elish_r150_qmp_display import PREFIX, command, connect


BUILD = Path('/mnt/elish-r150-build/r150')
UUID = '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2'
STAGE = BUILD / 'kernel-display.2O5N6i24/stage'
NATIVE = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build')
NATIVE_UUID = '5f6064ee-d6fe-43ed-8441-fba4a8476204'


def record(ino, name, mode, data=b'', rdev=(0, 0)):
    raw_name = name.encode('ascii') + b'\0'
    words = (ino, mode, 0, 0, 2 if mode & 0o170000 == 0o040000 else 1, 0, len(data), 0, 0, *rdev, len(raw_name), 0)
    header = ('070701' + ''.join(f'{word:08x}' for word in words)).encode('ascii') + raw_name
    return header + bytes((-len(header)) % 4) + data + bytes((-len(data)) % 4)


def await_text(proc, log, marker, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        text = log.read_text(errors='replace') if log.exists() else ''
        if re.search(r'DISPLAY_LAB FAIL|Kernel panic', text):
            raise RuntimeError(text[-3000:])
        if marker in text:
            return text
        if proc.poll() is not None:
            raise RuntimeError(f'QEMU stopped with {proc.returncode}: {text[-1500:]}')
        time.sleep(0.2)
    raise TimeoutError(f'No {marker}: {text[-1500:]}')


def pixel(path):
    data = path.read_bytes()
    header = re.match(rb'P6\s+(\d+)\s+(\d+)\s+255\s', data)
    assert header, path
    w, h = map(int, header.groups())
    assert w > 0 and h > 0 and len(data) - header.end() == 3 * w * h
    center = header.end() + 3 * ((h // 2) * w + w // 2)
    return w, h, data[center:center + 3].hex()


def capture(qmp, path, starting_id, expected):
    for attempt in range(20):
        command(qmp, starting_id + attempt, 'screendump', filename=str(path))
        w, h, color = pixel(path)
        if color == expected:
            return {'width': w, 'height': h, 'center_rgb': color, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        time.sleep(0.25)
    raise RuntimeError(f'Expected {expected}, got {color} from {path}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', type=Path, default=STAGE)
    stage = parser.parse_args().stage
    assert stage.resolve(strict=True) == stage and stage.name == 'stage' and stage.parent.name.startswith('kernel-display.')
    workspace = stage.parent.parent
    volumes = {NATIVE: NATIVE_UUID, BUILD: UUID}
    assert workspace in volumes
    volume = subprocess.check_output(['findmnt', '-n', '-o', 'UUID', '-T', workspace], text=True).strip()
    assert volume == volumes[workspace]
    kernel = stage / 'Image'
    sha, filename = (stage / 'Image.sha256').read_text().split()
    assert Path(filename) == kernel and kernel.resolve(strict=True) == kernel and hashlib.sha256(kernel.read_bytes()).hexdigest() == sha
    report = Path(tempfile.mkdtemp(prefix='display-runtime.', dir=workspace))
    print(f'Display probe directory: {report}', flush=True)
    sdk_root = NATIVE if (NATIVE / 'sdk/NATIVE-SDK-VERIFIED.json').is_file() else BUILD
    include = sdk_root / 'sdk/extracted/sysroot/usr/include/libdrm'
    init = report / 'init'
    source = Path(__file__).resolve().with_name('elish_r150_display_probe.c')
    subprocess.run(['aarch64-linux-gnu-gcc', '-I', str(include), '-O2', '-march=armv8.2-a', '-static',
                    '-Wall', '-Wextra', '-Werror', str(source), '-o', str(init)], check=True, timeout=45)
    archive = report / 'initramfs.cpio.gz'
    contents = (record(1, 'dev', 0o040755) + record(2, 'dev/console', 0o020600, rdev=(5, 1))
                + record(3, 'init', 0o100755, init.read_bytes()) + record(0, 'TRAILER!!!', 0))
    archive.write_bytes(gzip.compress(contents, mtime=0))
    lib = PREFIX / 'usr/lib/x86_64-linux-gnu'
    qemu = PREFIX / 'usr/bin/qemu-system-aarch64'
    serial = report / 'serial.log'
    with tempfile.TemporaryDirectory(prefix='r150drm-') as directory:
        endpoint = Path(directory) / 'qmp.sock'
        args = [qemu, '-L', PREFIX / 'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg,thread=multi',
                '-cpu', 'cortex-a76', '-smp', '2', '-m', '768', '-nodefaults', '-no-user-config', '-nic', 'none',
                '-display', 'none', '-serial', f'file:{serial}', '-monitor', 'none', '-no-reboot',
                '-qmp', f'unix:{endpoint},server=on,wait=off', '-device', 'virtio-gpu-pci,id=lab-gpu',
                '-device', 'virtio-keyboard-pci,id=lab-keyboard', '-device', 'virtio-tablet-pci,id=lab-tablet',
                '-kernel', kernel, '-initrd', archive, '-append', 'console=ttyAMA0,115200 rdinit=/init panic=1 acpi=off']
        env = {'PATH': '/usr/bin:/bin', 'HOME': str(report), 'LC_ALL': 'C',
               'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib / 'qemu')}
        with (report / 'qemu.log').open('xb') as log:
            proc = subprocess.Popen(list(map(str, args)), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                    env=env, cwd=report)
            try:
                with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as qmp:
                    assert 'QMP' in json.loads(qmp.readline())
                    command(qmp, 1, 'qmp_capabilities')
                    await_text(proc, serial, 'DISPLAY_LAB ready', 75)
                    before = capture(qmp, report / 'before.ppm', 10, '2667c4')
                    command(qmp, 40, 'input-send-event', events=[{'type': 'key', 'data': {'down': True, 'key': {'type': 'qcode', 'data': 'a'}}}])
                    command(qmp, 41, 'input-send-event', events=[{'type': 'key', 'data': {'down': False, 'key': {'type': 'qcode', 'data': 'a'}}}])
                    command(qmp, 42, 'input-send-event', events=[{'type': 'abs', 'data': {'axis': 'x', 'value': 13000}},
                                                                {'type': 'abs', 'data': {'axis': 'y', 'value': 19000}}])
                    command(qmp, 43, 'input-send-event', events=[{'type': 'btn', 'data': {'down': True, 'button': 'left'}}])
                    command(qmp, 44, 'input-send-event', events=[{'type': 'btn', 'data': {'down': False, 'button': 'left'}}])
                    text = await_text(proc, serial, 'DISPLAY_LAB PASS', 20)
                    after = capture(qmp, report / 'after.ppm', 50, '29a062')
                    mode = re.search(r'DISPLAY_LAB mode (\d+)x(\d+) driver=virtio_gpu connector=(\d+)', text)
                    assert mode and (before['width'], before['height']) == tuple(map(int, mode.groups()[:2]))
                    assert (before['width'], before['height']) == (after['width'], after['height'])
                    assert before['sha256'] != after['sha256']
                    command(qmp, 99, 'quit')
                assert proc.wait(timeout=10) == 0
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    result = {'kernel_sha256': sha, 'cpu': 'cortex-a76', 'guest': 'initramfs only', 'guest_disk': False,
              'driver': 'virtio_gpu', 'connector': int(mode[3]), 'verified_keyboard_and_pointer': True,
              'before': before, 'after': after, 'booted_fydeos': False}
    (report / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
