import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import elish04_build as b
from probe_elish_r150_qmp_display import command, connect


SECTOR=512
ROOT=106430464*SECTOR
TOTAL=245121024*SECTOR
RAMLOG=0xb0000000
RAMSIZE=0x400000
SPECS={1:('switch',48,16),34:('userdata',21495808,83886080),35:('esp',105381888,1048576),36:('linux',106430464,138688512)}
PASSED=['CHROME Chromium 150.0.7871.208','EXIT probe=CHROME status=0 signal=0 timed=0',
        'LIBS immediate-load=12/12','EXIT probe=LIBS status=0 signal=0 timed=0','READY input_nodes=']


def digest_segment(f,start,n):
    h=hashlib.sha256()
    with f.open('rb') as stream:
        stream.seek(start)
        while n:
            fragment=stream.read(min(n,8*1024**2)); b.require(fragment,'short read')
            h.update(fragment);n-=len(fragment)
    return h.hexdigest()


def disk_image(work,raw,wrong):
    disk=work/'fictional-gpt.raw'
    b.require(work.parent.parent==b.LAB and work.parent.name.startswith('c04-test.') and work.resolve()==work,work)
    with disk.open('xb') as out:out.truncate(TOTAL)
    b.require(disk.stat().st_nlink==1 and disk.is_file() and disk.resolve()==disk and not disk.samefile(raw),disk)
    specs=dict(SPECS)
    if wrong:specs[1]=('not-switch',48,16)
    argv=['sgdisk','--set-alignment=1']
    for num,(name,start,count) in specs.items():
        argv+=[f'--new={num}:{start}:{start+count-1}',f'--change-name={num}:{name}',f'--typecode={num}:8300']
    b.run([*argv,disk],log=work/'gpt-create.log')
    b.run(['sgdisk','--verify','--print',disk],log=work/'gpt-verify.log')
    gpt=json.loads(b.run(['sfdisk','--json',disk],log=work/'gpt.json'))['partitiontable']
    b.require(gpt['label']=='gpt' and gpt['sectorsize']==SECTOR and len(gpt['partitions'])==4,'bad test layout')
    for num,(name,start,count) in specs.items():
        e=next(p for p in gpt['partitions'] if p['name']==name)
        b.require((e['start'],e['size'])==(start,count) and e['node'].endswith(str(num)),e)
    marks=[(start*SECTOR,name+'-start') for num,(name,start,count) in specs.items() if num!=36]
    marks.extend([((start+count)*SECTOR-4096,name+'-end') for num,(name,start,count) in specs.items()])
    marks.append((ROOT+b.SIZE,'linux-tail'))
    with disk.open('r+b') as stream:
        for pos,name in marks:
            stream.seek(pos);stream.write(hashlib.sha256(('C04-'+name).encode()).digest()*128)
    b.run(['dd',f'if={raw}',f'of={disk}','bs=1M',f'seek={ROOT//2**20}','conv=notrunc,sparse,fsync','status=none'])
    b.require(digest_segment(disk,ROOT,b.SIZE)==b.sha(raw),'test root differs')
    disk.chmod(0o400)
    backing=work/'guest-writes.qcow2'
    b.run(['qemu-img','create','-q','-f','qcow2','-F','raw','-b',disk,'-o','cluster_size=4096',backing])
    return disk,backing,marks


def sample(disk,marks):
    return {name:digest_segment(disk,pos,n) for pos,name,n in [(0,'primary_gpt',34*512),(TOTAL-33*512,'backup_gpt',33*512),
            *((pos,name,4096) for pos,name in marks)]}


def virtual_dtb(args,env,work):
    dtb=work/'virt-ramoops.dtb'
    argv=list(map(str,args));idx=argv.index('-machine')+1
    argv[idx]+=f',dumpdtb={dtb}'
    b.run([*argv,'-serial','none'],env=env,cwd=work,log=work/'generate-dtb.log')
    b.require(b.run(['fdtget','-tx',dtb,'/memory@40000000','reg']).strip()=='0 40000000 0 b0000000','unexpected VM RAM')
    path='/reserved-memory'; node=path+'/ramoops@b0000000'
    b.run(['fdtput','-c',dtb,path]);b.run(['fdtput','-tx',dtb,path,'#address-cells','2']);b.run(['fdtput','-tx',dtb,path,'#size-cells','2'])
    b.run(['fdtput',dtb,path,'ranges']); b.run(['fdtput','-c',dtb,node]);b.run(['fdtput','-ts',dtb,node,'compatible','ramoops'])
    b.run(['fdtput','-tx',dtb,node,'reg','0',f'{RAMLOG:x}','0',f'{RAMSIZE:x}'])
    for key,value in [('console-size','200000'),('record-size','1000'),('ecc-size','10')]:b.run(['fdtput','-tx',dtb,node,key,value])
    b.run(['fdtput',dtb,node,'no-map']);return dtb


def wait_for(proc,log,markers,timeout):
    deadline=time.monotonic()+timeout
    while True:
        data=log.read_bytes() if log.is_file() else b''
        if any(x in data for x in markers) or b'ELISH04 STOP' in data or b'Kernel panic' in data:return data
        b.require(proc.poll() is None and time.monotonic()<deadline,f'No {markers!r}, exit={proc.poll()}, log={log}: {data[-1000:]!r}')
        time.sleep(0.25)


def trial(case,root,report,raw,archive):
    work=root/case;work.mkdir();out=report/case;out.mkdir()
    print('trial:',case,flush=True)
    env={'HOME':str(work),'TMPDIR':str(work),'PATH':'/usr/bin:/bin','LC_ALL':'C',
         'LD_LIBRARY_PATH':str(b.PREFIX/'usr/lib/x86_64-linux-gnu'),'QEMU_MODULE_DIR':str(b.PREFIX/'usr/lib/x86_64-linux-gnu/qemu')}
    gpu=case in ('virtio','compact-virtio');wrong=case=='wrong-p1';ram=case in ('ram','ram-disk','compact','compact-virtio');has_disk=case!='ram'
    kernel=b.LAB_KERNEL if gpu else b.KERNEL
    args=[b.QEMU,'-L',b.PREFIX/'usr/share/qemu','-machine','virt,gic-version=3','-accel','tcg,thread=multi',
          '-cpu','cortex-a76','-smp','2','-m','2816','-nodefaults','-no-user-config','-nic','none','-display','none','-monitor','none','-no-reboot']
    if gpu:
        args+=['-device','virtio-gpu-pci,id=gpu','-device','virtio-keyboard-pci,id=keyboard','-device','virtio-tablet-pci,id=tablet']
    if has_disk:
        disk,overlay,marks=disk_image(work,raw,wrong);before=sample(disk,marks)
        shutil.copyfile(work/'gpt.json',out/'gpt.json')
        args+=['-device','ich9-ahci,id=lab-ahci','-drive',f'file={overlay},if=none,id=only-disk,format=qcow2',
               '-device','ide-hd,drive=only-disk,bus=lab-ahci.0']
    tree=virtual_dtb(args,env,work)
    serial=work/'console.log'; qlog=out/'qemu.log'; sockpath=Path(tempfile.mkdtemp(prefix='e04-qmp-',dir='/tmp'))/'qmp'
    cmdline='console=ttyAMA0,115200 acpi=off loglevel=7 panic=1 '
    if ram:
        cmdline+='rdinit=/init'
        args+=['-initrd',archive]
    else:cmdline+='root=PARTLABEL=linux rw rootwait init=/sbin/init clk_ignore_unused pd_ignore_unused'
    args+=['-dtb',tree,'-kernel',kernel,'-append',cmdline,'-serial',f'file:{serial}','-qmp',f'unix:{sockpath},server=on,wait=off']
    (out/'command.json').write_text(json.dumps(list(map(str,args)),indent=2)+'\n')
    result={'case':case,'cpu':'cortex-a76','kernel_sha256':b.sha(kernel),'disk':has_disk,'ram_root':ram,'real_hardware':False,
            'payload_sha256':b.sha(archive) if ram else b.sha(raw)}
    with qlog.open('xb') as log:
        proc=subprocess.Popen(list(map(str,args)),env=env,cwd=work,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
        try:
            with connect(proc,sockpath) as sock,sock.makefile('rwb',buffering=0) as stream:
                b.require('QMP' in json.loads(stream.readline()),'QMP greeting')
                command(stream,1,'qmp_capabilities')
                trace=wait_for(proc,serial,[b'ELISH04 READY'],180)
                if gpu and b'ELISH04 READY' in trace:
                    for idx,down in enumerate((True,False)):
                        command(stream,10+idx,'input-send-event',events=[{'type':'key','data':{'down':down,'key':{'type':'qcode','data':'a'}}}])
                    command(stream,12,'input-send-event',events=[{'type':'abs','data':{'axis':'x','value':13000}},
                                                                 {'type':'abs','data':{'axis':'y','value':19000}}])
                    for idx,down in enumerate((True,False)):
                        command(stream,13+idx,'input-send-event',events=[{'type':'btn','data':{'down':down,'button':'left'}}])
                    trace=wait_for(proc,serial,[b'ELISH04 DONE'],20)
                    command(stream,15,'screendump',filename=str(work/'diagnostic.ppm'))
                command(stream,16,'stop')
                command(stream,17,'pmemsave',val=RAMLOG,size=RAMSIZE,filename=str(work/'ramoops.bin'))
                if has_disk:
                    stats=command(stream,18,'query-blockstats')
                    (out/'blockstats.json').write_text(json.dumps(stats,indent=2)+'\n')
                    result['bytes_written']=next(o['stats']['wr_bytes'] for o in stats if o.get('device')=='only-disk')
                command(stream,20,'quit')
            b.require(proc.wait(timeout=12)==0,'VM did not stop normally')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
            if serial.is_file():shutil.copyfile(serial,out/'console.log')
    ramlog=(work/'ramoops.bin').read_bytes()
    text=serial.read_text(errors='replace')
    lines=[line.split('ELISH04 ',1)[1].strip() for line in text.splitlines() if 'ELISH04 ' in line]
    print(*lines,sep='\n',flush=True)
    result['diagnostic']=lines
    result['ramoops_matches']=[line for line in lines if ('ELISH04 '+line).encode() in ramlog]
    (out/'ramoops-markers.txt').write_text('\n'.join(result['ramoops_matches'])+'\n')
    if has_disk:
        layers=json.loads(b.run(['qemu-img','map','--output=json',overlay]))
        changed=[(e['start'],e['start']+e['length']) for e in layers if e['depth']==0 and (e.get('data') or e.get('present'))]
        result['overlay_extents']=changed; result['protected_canaries_base_unchanged']=before==sample(disk,marks)
        result['only_rootfs_extents']=all(ROOT<=lo<hi<=ROOT+b.SIZE for lo,hi in changed)
        b.require(result['only_rootfs_extents'] and result['protected_canaries_base_unchanged'],'unexpected change outside diagnostic root')
        b.require(not ram or (not changed and result['bytes_written']==0),'RAM boot wrote to emulated disk')
    if (work/'diagnostic.ppm').exists():shutil.copyfile(work/'diagnostic.ppm',out/'diagnostic.ppm')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    b.require('Kernel panic' not in text and 'ELISH04 BEGIN' in text,'invalid init')
    if wrong:
        b.require('ELISH04 STOP reason=layout-mismatch' in text and 'ELISH04 CHROME' not in text,'negative case did not fail closed')
    else:
        b.require(all('ELISH04 '+k in text for k in PASSED) and 'ELISH04 STOP' not in text,'runtime checks missing')
        b.require(('ELISH04 BEGIN root=ram' if ram else 'ELISH04 BEGIN root=ext4-ro') in text,'unexpected root')
        if gpu:
            b.require('ELISH04 DONE classes=7' in text and 'driver=virtio_gpu' in text,'missing input/display')
            b.require('ELISH04 EXIT probe=GPU' in text and 'ELISH04 GPU ' in text,'no graphics probe')
    b.require(result['ramoops_matches']==lines,'ramoops capture incomplete')
    return result


def main():
    ap=argparse.ArgumentParser();ap.add_argument('bundle',type=Path);ap.add_argument('cases',nargs='+',choices=('ram','ram-disk','virtio','project','wrong-p1','compact','compact-virtio'))
    args=ap.parse_args();bundle=args.bundle.resolve(strict=True)
    b.require(bundle.parent==b.OUT and bundle.name.startswith('build-') and os.geteuid()!=0,'wrong workspace')
    manifest=json.loads((bundle/'build.json').read_text()); scratch=Path(manifest['scratch'])
    b.require(scratch.parent==b.LAB and scratch.resolve()==scratch and scratch.name.startswith('c04-build.'),scratch)
    raw=scratch/'roundtrip.ext4';archive=bundle/'elish04-initramfs.cpio.zst';small=bundle/'elish04-probe-only.cpio.zst'
    b.pin(b.KERNEL,b.KERNEL_HASH); b.pin(b.LAB_KERNEL,b.LAB_KERNEL_HASH);b.pin(b.QEMU,b.QEMU_HASH)
    b.pin(raw,manifest['raw_sha256']);b.pin(archive,manifest['outputs'][archive.name]['sha256'])
    if any(x.startswith('compact') for x in args.cases):b.pin(small,manifest['outputs'][small.name]['sha256'])
    b.require(raw.stat().st_size==b.SIZE and shutil.disk_usage('/mnt/d').free>9*1024**3,'disk or host reserve')
    report=Path(tempfile.mkdtemp(prefix='verify-',dir=bundle));print('REPORT',report,flush=True)
    root=Path(tempfile.mkdtemp(prefix='c04-test.',dir=b.LAB));print('LAB',root,flush=True)
    results=[]
    for case in args.cases:
        results.append(trial(case,root,report,raw,small if case.startswith('compact') else archive))
    b.pin(b.SOURCE,b.SOURCE_HASH);b.pin(raw,manifest['raw_sha256'])
    shutil.copyfile(Path(__file__), report/'elish04_verify.py')
    (report/'verified.json').write_text(json.dumps({'cases':results,'hardware_tested':False,
        'raw_sha256':manifest['raw_sha256'],'diagnostic_only':True,'ash_verified':False},indent=2)+'\n')
    print('Passed:',[r['case'] for r in results],flush=True)


if __name__=='__main__':main()
