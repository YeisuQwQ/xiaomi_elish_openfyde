import json
import shutil
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c


SOURCE=c.BASE/'fastboot-stage0-h_yh0wa8'
KERNEL_SHA='7af0bbefe203c4b573c18cdb7ec918c9a53e8e380a4f68b58ed27fab73d3a33b'
DTB_SHA='469a0fab1996d73782c97caa3150ff3397e3aef4419148e71ccc4592924ceee4'
IMAGE_SHA='830ffa20920afc647e93f5860dd85f0da533ef67d3e06cec58779ea2dbbd6dfc'


def main():
    b.require(SOURCE.resolve(strict=True)==SOURCE and SOURCE.parent==c.BASE,SOURCE)
    for name,digest in [('Image-stage0',KERNEL_SHA),('elish-csot-stage0.dtb',DTB_SHA),('elish04-csot-stage0-TEMP-ONLY.img',IMAGE_SHA)]:
        b.pin(SOURCE/name,digest)
    old=json.loads((SOURCE/'verify-stage0-tmry54oc/verified.json').read_text())
    b.require(old['v3_rebuild_byte_identical'] and old['image_sha256']==IMAGE_SHA and len(old['cases'])==2 and
              old['cases'][0]['ramoops_matches'] and all(not v['overlay_changes'] for v in old['cases']), 'baseline not verified')
    target=Path(tempfile.mkdtemp(prefix='fastboot-stage0-recovery-log-',dir=c.BASE))
    for name in ('Image-stage0','elish-csot-stage0.dtb','config-diff.json','setup-cable.patch'):
        shutil.copyfile(SOURCE/name,target/name)
        b.pin(target/name,b.sha(SOURCE/name))
    image=target/'Image-stage0'
    dtb=target/'elish-csot-stage0.dtb'
    c.recovery_ramoops(dtb)
    b.require(b.run(['fdtget','-ts',dtb,'/', 'model']).strip()=='Xiaomi Mi Pad 5 Pro (CSOT)' and
              b.run(['fdtget','-ts',dtb,'/',c.MARKER]).strip()==c.VALUE and
              all(b.run(['fdtget','-ts',dtb,node,'status']).strip()=='disabled' for node in
                  ('/soc@0/ufshc@1d84000','/soc@0/mmc@8804000')), 'board or storage flags differ')
    packed=c.pack(target,image,dtb)
    manifest=json.loads((SOURCE/'manifest.json').read_text())
    manifest.update({'baseline_package_sha256':IMAGE_SHA,'baseline_verification':str(SOURCE/'verify-stage0-tmry54oc/verified.json'),
                     'recovery_ramoops_layout':c.RECOVERY_LAYOUT, 'changes_since_baseline':'DTB ramoops geometry only',
                     'outputs':{f.name:{'bytes':f.stat().st_size,'sha256':b.sha(f)} for f in (image,dtb,packed)}})
    (target/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(target,flush=True)


if __name__=='__main__':main()
