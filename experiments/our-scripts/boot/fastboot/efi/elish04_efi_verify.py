import argparse
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import elish04_build as b
import elish04_efi_media as m
from elish04_verify import RAMLOG, RAMSIZE, PASSED, virtual_dtb
from probe_elish_r150_qmp_display import command, connect
from run_elish_r150_display_probe import record


BASELINE = b.LAB/'c04-test.l45uj1xt/compact/fictional-gpt.raw'
STOPS = {
    'missing-marker': 'ELISH04-EFI STOP marker',
    'missing-initrd': 'ELISH04-EFI STOP payload-hash',
    'damaged-dtb': 'ELISH04-EFI STOP payload-hash',
    'wrong-kernel': 'ELISH04-EFI STOP payload-hash',
}
NO_INIT = 'initrd-without-init'
NO_INIT_STOP = b'Requested init /elish04-no-disk-root failed'


def wait(proc, path, predicate, seconds):
    deadline = time.monotonic()+seconds
    while True:
        data = path.read_bytes() if path.exists() else b''
        if predicate(data):
            return data
        if proc.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError(f'UEFI milestone timeout; exit={proc.poll()} log={path}: {data[-1600:]!r}')
        time.sleep(0.5)


def overlay(work, path, name):
    b.require(path.is_file() and path.resolve()==path and work.parent==b.LAB and work.name.startswith('c04-uefi.'), path)
    dst=work/name
    b.run(['qemu-img','create','-q','-f','qcow2','-F','raw','-b', path, dst])
    return dst


def changes(path):
    return [item for item in json.loads(b.run(['qemu-img','map','--output=json',path])) if item['depth']==0 and (item.get('data') or item.get('present'))]


def stats(stream, serial, ids):
    items=command(stream,serial,'query-blockstats')
    out={}
    for ident in ids:
        matching=[p['stats'] for p in items if p.get('device')==ident]
        b.require(len(matching)==1,(ident,items))
        out[ident]=matching[0]
    return out


def make_args(work, code, vars_file, diagnostic, internal=None):
    args=[b.QEMU, '-L',b.PREFIX/'usr/share/qemu','-machine','virt,gic-version=3','-accel','tcg,thread=multi',
          '-cpu','cortex-a76','-smp','2','-m','2816','-nodefaults','-no-user-config','-nic','none','-display','none',
          '-monitor','none','-no-reboot','-drive',f'if=pflash,unit=0,format=raw,file={code},readonly=on',
          '-drive',f'if=pflash,unit=1,format=raw,file={vars_file}', '-device','qemu-xhci,id=usb',
          '-drive',f'if=none,id=removable,format=qcow2,file={diagnostic}',
          '-device','usb-storage,drive=removable,bus=usb.0,port=1,bootindex=1']
    if internal is not None:
        args += ['-device','ich9-ahci,id=ahci', '-drive',f'if=none,id=internal,format=qcow2,file={internal}',
                 '-device','ide-hd,drive=internal,bus=ahci.0']
    return args


def run_case(case, report, golden=None):
    work=Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
    print('CASE',case,work,flush=True)
    out=report/case
    out.mkdir()
    env={'HOME':str(work),'TMPDIR':str(work),'PATH':'/usr/bin:/bin','LC_ALL':'C',
         'LD_LIBRARY_PATH':str(b.PREFIX/'usr/lib/x86_64-linux-gnu'),'QEMU_MODULE_DIR':str(b.PREFIX/'usr/lib/x86_64-linux-gnu/qemu')}
    code=work/'code.fd'
    vars_file=work/'vars.fd'
    for dst,src in [(code,m.FIRMWARE/'AAVMF_CODE.fd'),(vars_file,m.FIRMWARE/'AAVMF_VARS.fd')]:
        shutil.copyfile(src,dst); b.require(b.sha(src)==b.sha(dst),dst)
    original_vars=b.sha(vars_file)
    internal=overlay(work,BASELINE,'internal.qcow2')
    if golden is None:
        disk=work/'removable-stub.raw'
        with disk.open('xb') as f: f.truncate(512*2**20)
        stub=overlay(work,disk,'stub.qcow2')
        dtb=virtual_dtb(make_args(work,code,vars_file,stub,internal),env,work)
        initrd=m.INITRAMFS
        if case==NO_INIT:
            empty=work/'no-init.cpio'
            empty.write_bytes(record(1,'dev',0o40755)+record(2,'dev/console',0o20600,rdev=(5,1))+record(0,'TRAILER!!!',0))
            initrd=work/'no-init.cpio.zst'
            b.run(['zstd','-q',empty,'-o',initrd])
        m.prepare(work,work/'tree',dtb,False,initrd)
        image=m.disk(work,work/'tree')
        shutil.copyfile(dtb,out/'virt-ramoops.dtb')
        shutil.copyfile(work/'early-grub.cfg',out/'embedded.cfg')
        (out/'golden-path.txt').write_text(str(image)+'\n')
    else:
        golden=golden.resolve(strict=True)
        b.require(golden.is_file() and golden.parent.parent==b.LAB and golden.parent.name.startswith('c04-uefi.'),golden)
        image=work/'negative-media.img'
        b.run(['cp','--sparse=always','--',golden,image])
        b.require(image.parent==work and image.is_file() and image.stat().st_nlink==1 and not image.samefile(golden), image)
        image.chmod(0o600)
        view=f'{image}@@{m.START*512}'
        if case=='missing-marker':
            b.run(['mdel','-i',view, '::/ELISH04/'+m.MARKER])
        elif case=='missing-initrd':
            b.run(['mdel','-i',view,'::/ELISH04/probe-only.cpio.zst'])
        elif case in ('damaged-dtb','wrong-kernel'):
            replacement=work/'replacement'
            replacement.write_bytes(b'invalid fixture\n')
            b.run(['mcopy','-o','-i',view,replacement,'::/ELISH04/'+('board.dtb' if case=='damaged-dtb' else 'Image')])
        else:
            raise ValueError(case)
    before=b.sha(image)
    image.chmod(0o400)
    removable=overlay(work,image,'removable.qcow2')
    args=make_args(work,code,vars_file,removable,internal)
    trace=work/'serial.log'
    qlog=out/'qemu.log'
    result={'case':case,'efi_media_sha256':before,'qemu_firmware_sha256':b.sha(code),'independent_efi_path':True,
            'direct_kernel_argument':False,'real_hardware':False,'virtio_gpu_test':False}
    with tempfile.TemporaryDirectory(prefix='e04-uefi-qmp-',dir='/tmp') as sd:
        sockpath=Path(sd)/'qmp'
        args+=['-serial',f'file:{trace}','-qmp',f'unix:{sockpath},server=on,wait=off']
        (out/'command.json').write_text(json.dumps(list(map(str,args)),indent=2)+'\n')
        with qlog.open('xb') as log:
            proc=subprocess.Popen(list(map(str,args)),env=env,cwd=work,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
            try:
                with connect(proc,sockpath) as sock,sock.makefile('rwb',buffering=0) as stream:
                    b.require('QMP' in json.loads(stream.readline()),'QMP greeting')
                    command(stream,1,'qmp_capabilities')
                    expected=NO_INIT_STOP if case==NO_INIT else STOPS.get(case,'ELISH04 READY').encode()
                    data=wait(proc,trace,lambda d: expected in d or b'ELISH04-EFI STOP' in d or b'Kernel panic' in d or b'grub> ' in d,240)
                    print(data[-2200:].decode(errors='replace'),flush=True)
                    if case in STOPS:
                        time.sleep(8)
                    command(stream,2,'stop')
                    result['block_stats']=stats(stream,3,['internal','removable'])
                    if case not in STOPS and b'ELISH04 READY' in data:
                        command(stream,4,'pmemsave',val=RAMLOG,size=RAMSIZE,filename=str(work/'ramoops.bin'))
                    command(stream,5,'quit')
                b.require(proc.wait(timeout=10)==0,'QEMU did not stop normally')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=10)
                    except subprocess.TimeoutExpired: proc.kill();proc.wait()
                if trace.is_file(): shutil.copyfile(trace,out/'serial.log')
    data=trace.read_bytes()
    result['diagnostic']=[x.split('ELISH04 ',1)[1].strip() for x in data.decode(errors='replace').splitlines() if 'ELISH04 ' in x]
    result['uefi_markers']=[x.strip() for x in data.decode(errors='replace').splitlines() if 'ELISH04-EFI' in x]
    result['changes']={'internal':changes(internal),'removable':changes(removable)}
    result['uefi_vars_changed']=b.sha(vars_file)!=original_vars
    b.require(b.sha(image)==before,'removable backing changed')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    for ident in ('internal','removable'):
        r=result['block_stats'][ident]
        b.require(not result['changes'][ident] and r['wr_bytes']==0 and r['wr_operations']==0 and r.get('unmap_operations',0)==0 and r.get('wr_highest_offset',0)==0,(ident,r))
    if case in STOPS:
        b.require(expected in data and b'ELISH04-EFI BOOT RAM ONLY' not in data and b'ELISH04 BEGIN' not in data and b'Kernel command line:' not in data,'loader did not stop in EFI')
    elif case==NO_INIT:
        b.require(expected in data and b'Kernel panic' in data and b'ELISH04-EFI VERIFIED' in data
                  and b'ELISH04-EFI BOOT RAM ONLY' in data and b'ELISH04 BEGIN' not in data, 'missing init did not stop in kernel')
        b.require(b'root=/dev/ram0' in data and b'root=PARTLABEL=linux' not in data
                  and b'Mounted root (ext4 filesystem)' not in data, 'missing init attempted the internal root')
    else:
        b.require(b'ELISH04-EFI VERIFIED' in data and b'ELISH04-EFI BOOT RAM ONLY' in data and b'ELISH04 BEGIN root=ram' in data and all(('ELISH04 '+x).encode() in data for x in PASSED),'missing runtime milestone')
        b.require(b'root=/dev/ram0' in data and b'root=PARTLABEL=linux' not in data and b'ELISH04 STOP' not in data and b'Kernel panic' not in data,'wrong kernel arguments')
        region=(work/'ramoops.bin').read_bytes()
        result['ramoops_matches']=[x for x in result['diagnostic'] if ('ELISH04 '+x).encode() in region]
        b.require(result['ramoops_matches']==result['diagnostic'],'ramoops incomplete')
        (out/'ramoops-markers.txt').write_text('\n'.join(result['ramoops_matches'])+'\n')
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return image


def main():
    p=argparse.ArgumentParser();p.add_argument('cases',nargs='+',choices=('good',NO_INIT,*STOPS));p.add_argument('--golden',type=Path)
    options=p.parse_args()
    m.inputs();b.require(BASELINE.is_file() and BASELINE.resolve()==BASELINE,'internal fixture missing')
    report=Path(tempfile.mkdtemp(prefix='verify-',dir=m.BASE));print('REPORT',report,flush=True)
    golden=options.golden
    for case in options.cases:
        if case=='good':golden=run_case(case,report)
        elif case==NO_INIT:run_case(case,report)
        else:
            b.require(golden is not None,'run good fixture first')
            run_case(case,report,golden)
    (report/'verified.json').write_text(json.dumps({'cases':options.cases,'real_hardware':False,'EFI_handoff':True,'Ash':False},indent=2)+'\n')
    print('Passed',options.cases,flush=True)


if __name__=='__main__':main()
