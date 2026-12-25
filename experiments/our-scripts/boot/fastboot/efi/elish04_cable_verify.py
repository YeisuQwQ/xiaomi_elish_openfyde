import argparse
import gzip
import hashlib
import json
import os
import shutil
import stat
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
from elish04_efi_verify import changes, overlay, stats
from elish04_verify import RAMLOG, RAMSIZE, virtual_dtb
from probe_elish_r150_qmp_display import command, connect
from run_elish_r150_display_probe import record


ORANGEFOX = Path('/mnt/d/YeisuQwQ/Downloads/elish.img')
ORANGEFOX_SHA = '9222c57e1c2250def7f4dfd1ebc232cd08de4c6550c5dcf2b9e5d0c4141b251f'
STOCK_MKBOOTIMG = Path('/mnt/d/YeisuQwQ/Downloads/elish-openfyde-port/mkbootimg/mkbootimg.py')
DISK = b.LAB/'c04-test.l45uj1xt/compact/fictional-gpt.raw'
PACKAGED = 'elish04-csot-stage0-TEMP-ONLY.img'
FOREIGN = 'root=PARTLABEL=linux rw rootwait rdinit=/vendor-init init=/sbin/init panic=3 bootconfig console=ttyAMA0,115200'
REJECT = b'ELISH04-CABLE STOP rejected device tree before device probing'
COMPLETE = b'ELISH04-CABLE COMPLETE'


def boot_parts(data, padded=False):
    magic, kernel_size, ram_size, osv, size, z0, z1, z2, z3, version, commandline = struct.unpack_from('<8s9I1536s', data)
    b.require(magic==b'ANDROID!' and size==1580 and version==3 and not any((z0,z1,z2,z3)), 'bad Android v3 header')
    b.require(kernel_size>0 and ram_size>0 and data[size:4096]==bytes(4096-size), 'bad payload/header padding')
    kstart=4096
    kstop=kstart+kernel_size
    rstart=(kstop+4095)&-4096
    rend=rstart+ram_size
    end=(rend+4095)&-4096
    b.require(rend<=len(data) and (end==len(data) or padded) and not any(data[kstop:rstart]) and not any(data[rend:end]), 'bad package boundaries')
    return {'os_version':osv,'kernel_start':kstart,'kernel_size':kernel_size,'ramdisk_start':rstart,
            'ramdisk_size':ram_size,'cmdline':commandline.split(b'\0',1)[0].decode('ascii')}, data[kstart:kstop], data[rstart:rend]


def wait_for(proc, file, tokens, timeout=95):
    end=time.monotonic()+timeout
    while True:
        data=file.read_bytes() if file.exists() else b''
        if any(tok in data for tok in tokens): return data
        b.require(proc.poll() is None and time.monotonic()<end, f'VM timed out/exited: {data[-1500:]!r}')
        time.sleep(0.25)


def saved_console(region):
    span=c.RECOVERY_LAYOUT['console-size']
    b.require(len(region)==RAMSIZE and span+c.RECOVERY_LAYOUT['pmsg-size']==RAMSIZE, 'wrong RAM reservation size')
    sig,start,used=struct.unpack_from('<III',region)
    b.require(sig==0x43474244 and 0 < used <= span-12 and 0 <= start <= used, 'unexpected console ring header')
    pmsg,=struct.unpack_from('<I',region,span)
    b.require(pmsg==sig,'pmsg header not found in second half')
    raw=region[12:12+used]
    return raw[start:]+raw[:start]


def fixture(work, out, kernel, valid, recovery_layout):
    env={'HOME':str(work),'TMPDIR':str(work),'PATH':'/usr/bin:/bin','LC_ALL':'C',
         'LD_LIBRARY_PATH':str(b.PREFIX/'usr/lib/x86_64-linux-gnu'),'QEMU_MODULE_DIR':str(b.PREFIX/'usr/lib/x86_64-linux-gnu/qemu')}
    writable=overlay(work,DISK,'internal.qcow2')
    args=[b.QEMU,'-L',b.PREFIX/'usr/share/qemu','-machine','virt,gic-version=3','-accel','tcg,thread=multi',
          '-cpu','cortex-a76','-smp','2','-m','2816','-nodefaults','-no-user-config','-nic','none',
          '-display','none','-monitor','none','-no-reboot', '-device','ich9-ahci,id=sata',
          '-drive',f'if=none,format=qcow2,id=internal,file={writable}', '-device','ide-hd,drive=internal,bus=sata.0']
    dtb=virtual_dtb(args,env,work)
    if recovery_layout: c.recovery_ramoops(dtb)
    if valid: b.run(['fdtput','-t','s',dtb,'/',c.MARKER,c.VALUE])
    b.run(['fdtput','-t','s',dtb,'/chosen','stdout-path','/pl011@9000000'])
    external=work/'foreign.cpio.gz'
    external.write_bytes(gzip.compress(record(1,'init',0o100755,b'external init must not be unpacked') + record(0,'TRAILER!!!',0),mtime=0))
    log=work/'serial.log'
    (out/'injected-inputs.json').write_text(json.dumps({'DTB_marker':c.VALUE if valid else None,'external_cmdline':FOREIGN,
        'external_init_arm64':False,'external_initramfs_sha256':b.sha(external)},indent=2)+'\n')
    with tempfile.TemporaryDirectory(prefix='e04-cable-qmp-',dir='/tmp') as sd, (work/'qemu.log').open('xb') as qlog:
        endpoint=Path(sd)/'qmp'
        args+=['-kernel',kernel,'-dtb',dtb,'-initrd',external,'-append',FOREIGN,'-serial',f'file:{log}',
               '-qmp',f'unix:{endpoint},server=on,wait=off']
        (out/'command.json').write_text(json.dumps(list(map(str,args)),indent=2)+'\n')
        proc=subprocess.Popen([str(arg) for arg in args],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=qlog,stderr=subprocess.STDOUT)
        try:
            with connect(proc,endpoint) as sock, sock.makefile('rwb',buffering=0) as stream:
                b.require('QMP' in json.loads(stream.readline()),'QMP greeting')
                command(stream,1,'qmp_capabilities')
                text=wait_for(proc,log,(COMPLETE,REJECT,b'Kernel panic',b'ELISH04-CABLE STOP'))
                time.sleep(1.5)
                command(stream,2,'stop')
                disk=stats(stream,3,['internal'])['internal']
                ram=work/'ramoops.bin'
                if valid:
                    command(stream,4,'pmemsave',val=RAMLOG,size=RAMSIZE,filename=str(ram))
                command(stream,5,'quit')
            b.require(proc.wait(timeout=8)==0,'QEMU did not stop normally')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=7)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
            for name in ('serial.log','qemu.log'):
                if (work/name).is_file():shutil.copyfile(work/name,out/name)
    extents=changes(writable)
    b.require(not extents and not any(disk[k] for k in ('wr_bytes','wr_operations','failed_wr_operations','unmap_operations')), 'guest disk changed')
    text=log.read_bytes()
    lines=[x.strip() for x in text.decode(errors='replace').splitlines() if 'ELISH04-CABLE ' in x]
    b.require(b'Kernel panic' not in text and b'VFS: Mounted root (ext4 filesystem)' not in text, 'unwanted root/panic')
    if valid:
        b.require(COMPLETE in text and b'ELISH04-CABLE accepted diagnostic device tree' in text and REJECT not in text, 'init did not reach completion')
        b.require(b'Kernel command line: '+c.CMDLINE.encode() in text and FOREIGN.encode() not in text, 'foreign arguments took effect')
        b.require(b'Run /init as init process' in text and b'Run /vendor-init' not in text, 'wrong init')
        pstore=ram.read_bytes()
        if recovery_layout: pstore=saved_console(pstore)
        values=[line.split('ELISH04-CABLE ',1)[1] for line in lines]
        b.require(values and all(('ELISH04-CABLE '+value).encode() in pstore for value in values), 'RAM log missing')
        (out/'ramoops-markers.txt').write_text('\n'.join(values)+'\n',encoding='utf-8')
    else:
        b.require(REJECT in text and b'Run /init as init process' not in text and b'Attached SCSI disk' not in text and COMPLETE not in text,
                  'unmarked DT did not stop early')
    print(*lines,sep='\n',flush=True)
    return {'accepted_dtb':valid,'diagnostic':lines,'block_stats':disk,'overlay_changes':extents,'ramoops_matches':valid,
            'decoded_recovery_console_layout':valid and recovery_layout}


def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path); options=p.parse_args()
    source=options.build.resolve(strict=True)
    b.require(os.geteuid()!=0 and source.parent==c.BASE and source.name.startswith('fastboot-stage0-'), source)
    manifest=json.loads((source/'manifest.json').read_text())
    for item in ('Image-stage0','elish-csot-stage0.dtb',PACKAGED): b.pin(source/item,manifest['outputs'][item]['sha256'])
    b.pin(ORANGEFOX,ORANGEFOX_SHA); b.pin(b.QEMU,b.QEMU_HASH)
    our=(source/PACKAGED).read_bytes()
    fields, kdt, rd=boot_parts(our)
    ref, _, _=boot_parts(ORANGEFOX.read_bytes(),padded=True)
    image=(source/'Image-stage0').read_bytes()
    offset=c.dt_offset(image)
    b.require(offset==manifest['dtb_offset_from_image_start'] and fields['cmdline']==c.CMDLINE and
              kdt==image+bytes(offset-len(image))+(source/'elish-csot-stage0.dtb').read_bytes() and
              gzip.decompress(rd)==record(0,'TRAILER!!!',0) and len(our)<ORANGEFOX.stat().st_size, 'payload mismatch')
    compiled=c.cfg(c.embedded(source/'Image-stage0'))
    dtb=source/'elish-csot-stage0.dtb'
    recovery_layout=manifest.get('recovery_ramoops_layout')==c.RECOVERY_LAYOUT
    if recovery_layout:
        b.require(b.run(['fdtget','-tx',dtb,c.RAMOOPS,'reg']).split()==['0','b0000000','0','400000'], 'wrong real DTB reservation')
        b.require(all(int(b.run(['fdtget','-tx',dtb,c.RAMOOPS,k]).strip(),16)==v for k,v in c.RECOVERY_LAYOUT.items()), 'wrong real DTB layout')
    required=['SECURITY','SECURITY_SELINUX','MODULE_SIG','SECCOMP','CMDLINE_FORCE','INITRAMFS_FORCE','PSTORE_CONSOLE']
    b.require(all(compiled.get(name)=='y' for name in required) and
              all(compiled.get(name,'n')=='n' for name in (*c.BLOCK_OFF,'BOOT_CONFIG','BLK_DEV_RAM')), 'guard config mismatch')
    b.require(compiled.get('CMDLINE')==json.dumps(c.CMDLINE), 'unexpected embedded command line')
    b.require(DISK.is_file() and DISK.resolve(strict=True)==DISK and stat.S_ISREG(DISK.lstat().st_mode),'missing isolated disk fixture')
    report=Path(tempfile.mkdtemp(prefix='verify-stage0-',dir=source)); print('REPORT',report,flush=True)
    native=Path(tempfile.mkdtemp(prefix='c04-uefi.',dir=b.LAB))
    kfile=native/'v3-kernel-with-dtb'
    rfile=native/'v3-ramdisk.cpio.gz'
    kfile.write_bytes(kdt);rfile.write_bytes(rd)
    control=native/'aosp-control.img'
    b.run(['python3','-B',STOCK_MKBOOTIMG,'--header_version','3','--kernel',kfile,'--ramdisk',rfile,
           '--cmdline',c.CMDLINE,'-o',control],timeout=40)
    b.require(control.read_bytes()==our,'local AOSP mkbootimg disagrees with packed image')
    fresh=[]
    for label,valid in [('expected-dtb',True),('unmarked-dtb',False)]:
        work=Path(tempfile.mkdtemp(prefix='c04-uefi.',dir=b.LAB)); dest=report/label;dest.mkdir()
        print('CASE',label,work,flush=True)
        fresh.append(fixture(work,dest,source/'Image-stage0',valid,recovery_layout))
    (report/'verified.json').write_text(json.dumps({'v3_rebuild_byte_identical':True,'header':fields,'orangefox_header':ref,
        'image_sha256':hashlib.sha256(our).hexdigest(),'cases':fresh,'real_hardware_tested':False,
        'not_tested':['ABL accepts v3 with the appended CSOT DTB','bootloader passes the marked CSOT DTB', 'Adreno/CSOT initialization',
                      'ramoops retention across a real reboot','Chromium/Ash in mainline'], 'authorized_to_flash':False},indent=2)+'\n')
    print('Stage-0 offline verification passed', report,flush=True)


if __name__=='__main__':main()
