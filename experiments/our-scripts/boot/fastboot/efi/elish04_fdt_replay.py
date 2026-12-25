import argparse
import hashlib
import json
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
from elish04_cable_verify import boot_parts
from elish04_verify import virtual_dtb
from probe_elish_r150_qmp_display import command, connect


LOAD = 0xA0080000
ABL_FDT = 0xAFDB1000
STUB = 0x40200000
RECEIPT = 0x40210000
RAMOOPS = 0xB0000000
VENDOR_BOOT = Path('/mnt/d/123pan/Downloads/elish/elish_images_V14.0.5.0.TKYCNXM_13.0/images/vendor_boot.img')
VENDOR_TREE_HASHES = (
    '324049d746aaa16ada3b425ea5eed30f6d49a90c9d63d5e57ea5a632c27becb8',
    '0bd93f077080a6e3bedff5cf384ff97fc863667c59e3379cbbe5bbc165c4168e',
    'afc3540645e5a11351532ce2b5384f27acfb412ee0780ff5a57d72301d5ddb52',
    '2a2bfc44b96583fb9d7f29de4fd6b0a6eb522b33fdd2dd3bda12f873649ea0d5',
)
DONE = b'ELISH04-CABLE COMPLETE'
MARKERS = (b'ELISH04-BEFORE-START-KERNEL', b'ELISH04-AFTER-EARLY-MAP', b'ELISH04-AFTER-MAP-KERNEL', b'ELISH04-MMU-BEFORE-SCTLR')


def loader(path, addr, start=False):
    spec = f'loader,file={path},addr={addr:#x},force-raw=on'
    return ['-device', spec+(',cpu-num=0' if start else '')]


def trampoline(work, address):
    asm = work/'handoff.S'
    asm.write_text(chr(10).join([
        '.text', '.global _start', '_start:', f'ldr x0, ={address:#x}',
        f'ldr x4, ={RECEIPT:#x}', 'str x0, [x4]', 'mrs x5, CurrentEL',
        'str x5, [x4, #8]', 'dsb sy', 'mov x1, xzr', 'mov x2, xzr',
        'mov x3, xzr', f'ldr x8, ={LOAD:#x}', 'br x8', '.ltorg', '',
    ]), encoding='ascii')
    b.run(['aarch64-linux-gnu-as', asm, '-o', work/'handoff.o'])
    dest = work/'handoff.bin'
    b.run(['aarch64-linux-gnu-objcopy', '-O', 'binary', '-j', '.text', work/'handoff.o', dest])
    return dest


def snapshot(stream, ident, addr, size, dest):
    command(stream, ident, 'pmemsave', val=addr, size=size, filename=str(dest))
    raw = dest.read_bytes()
    b.require(len(raw) == size, f'incomplete guest snapshot at {addr:#x}')
    return raw


def trial(out, root, base, env, name, image, addr, tree, external):
    work = root/name
    work.mkdir()
    dest = out/name
    dest.mkdir()
    serial = work/'serial.log'
    args = base+['-S', '-serial', f'file:{serial}']+loader(trampoline(work, addr), STUB, True)+loader(image, LOAD)
    if external is not None:
        args += loader(external, addr)
    with tempfile.TemporaryDirectory(prefix='elish-fdt-', dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
        endpoint = Path(sd)/'qmp'
        args += ['-qmp', f'unix:{endpoint},server=on,wait=off']
        (dest/'command.json').write_text(json.dumps(list(map(str,args)), indent=2)+chr(10))
        proc = subprocess.Popen(list(map(str,args)), cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=qlog, stderr=subprocess.STDOUT)
        try:
            with connect(proc,endpoint) as sock, sock.makefile('rwb', buffering=0) as stream:
                b.require('QMP' in json.loads(stream.readline()), 'QMP greeting')
                command(stream, 1, 'qmp_capabilities')
                b.require(snapshot(stream, 2, addr, len(tree), work/'tree.saved') == tree, 'unexpected guest FDT bytes')
                command(stream, 3, 'cont')
                deadline = time.monotonic()+24
                while time.monotonic() < deadline:
                    text = serial.read_bytes() if serial.is_file() else b''
                    if any(k in text for k in (DONE, b'ELISH04-CABLE STOP', b'Kernel panic')):
                        break
                    b.require(proc.poll() is None, f'QEMU exited: {proc.poll()}')
                    time.sleep(0.25)
                command(stream, 4, 'stop')
                x0, el = struct.unpack('<QQ', snapshot(stream, 5, RECEIPT, 16, work/'handoff.saved'))
                b.require(x0 == addr and el in (4,8), 'explicit register handoff not observed')
                page = snapshot(stream, 6, RAMOOPS, 4096, dest/'ramoops.bin')
                regs = command(stream, 7, 'human-monitor-command', **{'command-line':'info registers'})
                (dest/'registers.txt').write_text(regs)
                command(stream, 8, 'quit')
            b.require(proc.wait(timeout=8) == 0, 'QEMU did not exit normally')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=8)
            for path in (serial, work/'qemu.log'):
                if path.is_file():
                    (dest/path.name).write_bytes(path.read_bytes())
    sig, start, used = struct.unpack_from('<III', page)
    data = page[12:12+used] if sig == 0x43474244 and start == 0 and 0 < used <= 256 else b''
    text = (dest/'serial.log').read_bytes()
    result = {'case':name, 'handoff_x0':hex(x0), 'handoff_el':el >> 2,
              'fdt_sha256':hashlib.sha256(tree).hexdigest(),
              'guest_fdt_bytes_verified':len(tree),
              'last_direct_marker':next((k.decode() for k in MARKERS if k in data), None),
              'diagnostic_complete':DONE in text, 'kernel_panic':b'Kernel panic' in text, 'serial_bytes':len(text)}
    print(json.dumps(result), flush=True)
    return result


def stock_cases(root):
    b.require(VENDOR_BOOT.resolve(strict=True) == VENDOR_BOOT and VENDOR_BOOT.is_file(), 'unexpected vendor_boot path')
    with VENDOR_BOOT.open('rb') as src:
        header = src.read(4096)
        b.require(header[:8] == b'VNDRBOOT', 'wrong vendor_boot magic')
        version, page, _, _, ramdisk = struct.unpack_from('<5I',header,8)
        size, dtbs = struct.unpack_from('<II',header,2096)
        b.require((version,page,size,ramdisk,dtbs)==(3,4096,2112,2230,1613832), 'unexpected stock header')
        start = ((size+page-1)//page+(ramdisk+page-1)//page)*page
        src.seek(start)
        data = src.read(dtbs)
    b.require(len(data)==dtbs, 'short vendor DTB section')
    cases, index = [], []
    offset = 0
    for i, expected in enumerate(VENDOR_TREE_HASHES):
        b.require(data[offset:offset+4] == bytes.fromhex('d00dfeed'), f'bad stock DTB {i}')
        length, = struct.unpack_from('>I',data,offset+4)
        b.require(40 <= length <= len(data)-offset, f'bad stock DTB length {i}')
        tree = data[offset:offset+length]
        b.require(hashlib.sha256(tree).hexdigest()==expected, f'stock DTB checksum mismatch {i}')
        label = f'stock-v14-dtb-{i}'
        f = root/(label+'.dtb')
        f.write_bytes(tree)
        props = set(b.run(['fdtget','-p',f,'/']).splitlines())
        model = b.run(['fdtget','-ts',f,'/','model']).strip() if 'model' in props else None
        compatible = b.run(['fdtget','-ts',f,'/','compatible']).strip() if 'compatible' in props else None
        index.append({'case':label,'offset_within_section':offset,'bytes':length,'sha256':expected,
                      'model':model,'compatible':compatible,'run':length>1024})
        if length>1024:
            cases.append((label,ABL_FDT,tree,f))
        offset+=length
    b.require(offset==len(data) and len(cases)==3, 'unexpected vendor DTB chain')
    return cases,index


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stock-only',action='store_true')
    options = parser.parse_args()
    b.pin(b.QEMU,b.QEMU_HASH)
    v14 = c.BASE/'fastboot-stage0-early-v14-vly4rez1'
    image = v14/'Image-stage0-early10'
    board = v14/'elish-csot-stage0.dtb'
    package = v14/'elish04-csot-stage0-early-v14-TEMP-ONLY.img'
    b.pin(image,'d7360a978494d4802c38754ccea0bcd858954367b6097c898879b3b1d4b475a3')
    b.pin(package,'36695c274eee1525c5ce0c10f8e22d8081d5e64ef55b07591c8e1c8234b8625f')
    b.pin(board,'2735da089dbd99253b7e3ae8c6b2e6f1938af3087d69bcc1e288896b6b8fa9f0')
    raw, csot = image.read_bytes(), board.read_bytes()
    b.require(boot_parts(package.read_bytes())[1] == raw and raw.count(csot) == 1, 'image/package/DTB mismatch')
    inside = LOAD+raw.index(csot)
    out = Path(tempfile.mkdtemp(prefix='offline-fdt-replay-', dir=c.BASE))
    root = Path(tempfile.mkdtemp(prefix='c04-fdt-replay.', dir=b.LAB))
    print('REPORT',out,flush=True)
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    env = {'HOME':str(root),'TMPDIR':str(root),'PATH':'/usr/bin:/bin','LC_ALL':'C','LD_LIBRARY_PATH':str(lib),'QEMU_MODULE_DIR':str(lib/'qemu')}
    base = [b.QEMU,'-L',b.PREFIX/'usr/share/qemu','-machine','virt,gic-version=3','-accel','tcg',
            '-cpu','cortex-a76','-smp','1','-m','2816','-nodefaults','-no-user-config','-nic','none',
            '-display','none','-monitor','none','-no-reboot']
    dtb = virtual_dtb(base,env,root)
    c.recovery_ramoops(dtb)
    receipt = '/reserved-memory/replay-receipt@40210000'
    b.run(['fdtput','-c',dtb,receipt])
    b.run(['fdtput','-tx',dtb,receipt,'reg','0',f'{RECEIPT:x}','0','1000'])
    b.run(['fdtput',dtb,receipt,'no-map'])
    b.run(['fdtput','-ts',dtb,'/',c.MARKER,c.VALUE])
    b.run(['fdtput','-ts',dtb,'/chosen','bootargs',c.CMDLINE])
    fixture = dtb.read_bytes()
    cases = [('virt-control',0x88000000,fixture,dtb), ('virt-abl-address',ABL_FDT,fixture,dtb),
             ('csot-external',ABL_FDT,csot,board), ('csot-embedded',inside,csot,None)]
    stock = None
    if options.stock_only:
        cases,stock = stock_cases(root)
    results = [trial(out,root,base,env,name,image,addr,data,external) for name,addr,data,external in cases]
    (out/'results.json').write_text(json.dumps({'scope':'QEMU only; no tablet commands or guest disks',
        'image_sha256':b.sha(image),'image_load_address':hex(LOAD),'embedded_dtb_address':hex(inside),
        'stock_dtb_inventory':stock,'results':results},indent=2)+chr(10))
    if not options.stock_only:
        b.require(all(r['diagnostic_complete'] or r['last_direct_marker']==MARKERS[0].decode() for r in results[:2]), 'virtual DTB controls did not reach late markers')


if __name__ == '__main__':
    main()
