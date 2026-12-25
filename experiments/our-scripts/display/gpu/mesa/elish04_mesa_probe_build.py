import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, '/mnt/e/AI2/tmp')
import elish04_build as b
from elish04_userland_slim_build import CpioBuilder

MESA = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
TREE = b.LAB/'c04-build.ips_8n65/tree'
INC = b.LAB.parent/'native-d-build/sdk/extracted/sysroot/usr/include'


def main():
    out = Path(sys.argv[1]).resolve(strict=True)
    # Rebuild probe against new Mesa libgbm/libEGL headers from source tree
    msrc = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/mesa-25.0.7')
    probe_out = out/'probe'
    sysroot = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/sdk/extracted/sysroot')
    links = [MESA/'src/gbm/libgbm.so.1.0.0', MESA/'src/egl/libEGL.so.1.0.0']
    # compile against headers in sysroot (gbm.h/EGL are ABI stable) and link against the new libs
    b.run(['aarch64-linux-gnu-gcc', '-O2', '-march=armv8.2-a+norcpc', '-fstack-protector-strong',
           '-D_FORTIFY_SOURCE=2', '-Wl,-z,relro,-z,now', '-idirafter', str(INC),
           '/mnt/e/AI2/tmp/elish04_check.c',
           '-Wl,--allow-shlib-undefined',
           '-Wl,-rpath-link,'+str(MESA/'src/gbm')+':'+str(MESA/'src/egl'),
           str(MESA/'src/gbm/libgbm.so.1.0.0'), str(MESA/'src/egl/libEGL.so.1.0.0'), '-ldl',
           '-o', str(probe_out)], log=out/'compile-probe.log')
    b.require(b.elf_deps(probe_out), 'probe not dynamic')

    c = CpioBuilder()
    for name in ('dev', 'proc', 'sys', 'tmp', 'run', 'sbin', 'lib', 'lib64', 'usr', 'usr/lib64',
                 'usr/lib64/dri', 'usr/local', 'usr/local/lib', 'usr/local/lib/gbm'):
        c.add_dir(name)
    c.emit('dev/console', 0o20600, rdev=(5, 1))
    c.emit('dev/kmsg', 0o20600, rdev=(1, 11))
    c.emit('dev/null', 0o20666, rdev=(1, 3))
    c.emit('dev/zero', 0o20666, rdev=(1, 5))
    c.emit('sbin/probe', 0o100755, probe_out.read_bytes())
    render_bin = out/'render'
    b.require(render_bin.is_file() and render_bin.stat().st_size>1000, 'render probe missing')
    c.emit('sbin/render', 0o100755, render_bin.read_bytes())
    c.emit('sbin/init', 0o100755, (Path('/mnt/e/AI2/tmp/elish-r150-cable/slim-out-7mwfh4iy')/'check').read_bytes()
           if False else c_init(out))
    c.emit('init', 0o120777, link='sbin/init')
    c.emit('lib/ld-linux-aarch64.so.1', 0o120777, link='../lib64/ld-linux-aarch64.so.1')
    extra = []
    mesa_libs = {
        'usr/local/lib/gbm/dri_gbm.so': MESA/'src/gbm/backends/dri/dri_gbm.so',
        'usr/lib64/libgallium-25.0.7.so': MESA/'src/gallium/targets/dri/libgallium-25.0.7.so',
        'usr/lib64/libgbm.so.1.0.0': MESA/'src/gbm/libgbm.so.1.0.0',
        'usr/lib64/libEGL.so.1.0.0': MESA/'src/egl/libEGL.so.1.0.0',
        'usr/lib64/libGLESv2.so.2.0.0': MESA/'src/mapi/es2api/libGLESv2.so.2.0.0',
    }
    for name, src in mesa_libs.items():
        c.add_file(name, src)
    # symlinks for SONAMEs
    for link, target in [('usr/lib64/libgbm.so.1', 'libgbm.so.1.0.0'), ('usr/lib64/libEGL.so.1', 'libEGL.so.1.0.0'),
                         ('usr/lib64/libGLESv2.so.2', 'libGLESv2.so.2.0.0'),
                         ('usr/lib64/dri/msm_dri.so', '../libgallium-25.0.7.so'),
                         ('usr/lib64/dri/freedreno_dri.so', '../libgallium-25.0.7.so')]:
        c.emit(link, 0o120777, link=target)
    # runtime libs from FydeOS tree
    for rel in ['lib64/ld-linux-aarch64.so.1', 'lib64/libc.so.6', 'lib64/libm.so.6',
                'usr/lib64/libgcc_s.so.1', 'usr/lib64/libc++.so.1.0', 'usr/lib64/libc++abi.so.1.0',
                'usr/lib64/libdrm.so.2.124.0', 'usr/lib64/libexpat.so.1.8.10',
                'usr/lib64/libz.so.1.3.1', 'usr/lib64/libzstd.so.1.5.2', 'usr/lib64/libudev.so.1.7.2']:
        c.add_file(rel, TREE/rel)
    for link, target in [('usr/lib64/libc++.so.1', 'libc++.so.1.0'), ('usr/lib64/libc++abi.so.1', 'libc++abi.so.1.0'),
                         ('usr/lib64/libdrm.so.2', 'libdrm.so.2.124.0'), ('usr/lib64/libexpat.so.1', 'libexpat.so.1.8.10'),
                         ('usr/lib64/libz.so.1', 'libz.so.1.3.1'), ('usr/lib64/libzstd.so.1', 'libzstd.so.1.5.2'),
                         ('usr/lib64/libudev.so.1', 'libudev.so.1.7.2')]:
        c.emit(link, 0o120777, link=target)
    for f in ['lib/firmware/qcom/a650_sqe.fw', 'lib/firmware/qcom/a650_gmu.bin',
              'lib/firmware/qcom/sm8250/xiaomi/elish/a650_zap.mbn', 'lib/firmware/novatek/nt36523-csot.bin']:
        c.add_file(f, TREE/f)
    cpio = out/'mesa.cpio'
    c.finish(cpio)
    gz = out/'mesa.cpio.gz'
    gz.write_bytes(gzip.compress(cpio.read_bytes(), compresslevel=3, mtime=0))
    print('cpio', cpio.stat().st_size, 'gzip', gz.stat().st_size, flush=True)


def c_init(out):
    # use existing compiled slim init from previous build if present; else compile
    existing = Path('/mnt/e/AI2/tmp/elish-r150-cable/slim-out-7mwfh4iy/check')
    b.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-march=armv8.2-a+norcpc', '-Wall', '-Wextra', '-Werror',
           '-I', INC/'libdrm', '/mnt/e/AI2/tmp/elish04_slim_init.c', '-o', str(existing)], log=out/'compile-init.log')
    return existing.read_bytes()


if __name__ == '__main__':
    main()
