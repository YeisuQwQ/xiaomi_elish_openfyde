set -euo pipefail

lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
source="$lab/rootdev-9c3929cc"
reference=/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs/usr/lib64/librootdev.so.1.0
pin=9c3929cc9f7b9d3fd11783bff6f90ebd52847aaa
tree=60b082d94ded6e7f6c9b76b75150b9f3431bb27a
test "$(git -C "$source" rev-parse HEAD)" = "$pin"
test "$(git -C "$source" rev-parse 'HEAD^{tree}')" = "$tree"
work=$(mktemp -d "$lab/rootdev-fixed.XXXXXXXX")
printf 'rootdev lab directory: %s\n' "$work"
mkdir "$work/src" "$work/stage"
git -C "$source" archive HEAD | tar -x -C "$work/src"
python3 - "$work" <<'PY'
import difflib
import sys
from pathlib import Path

work = Path(sys.argv[1])
target = work / 'src/rootdev.c'
original = target.read_text()
updated = original


def change(old, new):
    global updated
    if updated.count(old) != 1:
        raise SystemExit(f'Unexpected upstream source near {old!r}')
    updated = updated.replace(old, new, 1)


change('char candidate[10];  /* TODO(wad) system-provided constant? */', 'char candidate[32];')
change('read(fd, candidate, sizeof(candidate));', 'read(fd, candidate, sizeof(candidate) - 1);')
start = 'int rootdev_get_device(char *dst, size_t size, dev_t dev,\n'
helper = '''static bool match_sysfs_devt(char *dst, size_t size, dev_t dev) {
  char key[64];
  char attr[sizeof(key) + sizeof("/dev")];
  char link[PATH_MAX];
  int n;
  ssize_t len;
  const char *name;

  if (!dev || !size)
    return false;
  n = snprintf(key, sizeof(key), "/sys/dev/block/%u:%u", major(dev), minor(dev));
  if (n <= 0 || (size_t)n >= sizeof(key))
    return false;
  n = snprintf(attr, sizeof(attr), "%s/dev", key);
  if (n <= 0 || (size_t)n >= sizeof(attr) || devt_from_file(attr) != dev)
    return false;
  len = readlink(key, link, sizeof(link) - 1);
  if (len <= 0 || (size_t)len >= sizeof(link) - 1)
    return false;
  link[len] = '\\0';
  name = strrchr(link, '/');
  if (!name || !name[1] || !strcmp(name + 1, ".") || !strcmp(name + 1, ".."))
    return false;
  n = snprintf(dst, size, "%s", name + 1);
  return n > 0 && (size_t)n < size;
}

'''
change(start, helper + start)
needle = '  if (match_sysfs_device(dst, size, dst, &dev, 0) <= 0) {\n'
change(needle, needle + '    if (!strcmp(search, kDefaultSearchPath) && match_sysfs_devt(dst, size, dev))\n'
       '      return 0;\n')
target.write_text(updated)
diff = difflib.unified_diff(original.splitlines(keepends=True), updated.splitlines(keepends=True),
                            fromfile='a/rootdev.c', tofile='b/rootdev.c')
(work / 'rootdev-dynamic-devt.patch').write_text(''.join(diff))
PY
make -C "$work/src" OUT="$work/stage" CC='clang --target=aarch64-linux-gnu' \
    CFLAGS='-Wall -Wextra -Werror -Wno-sign-compare -O2 -march=armv8.2-a -fstack-protector-strong' \
    LDFLAGS='-fuse-ld=lld -Wl,-z,defs,-z,now,-z,relro' > "$work/build.log" 2>&1 || {
    tail -40 "$work/build.log" >&2
    exit 1
}
python3 - "$reference" "$work/stage/librootdev.so.1.0" <<'PY'
import re
import subprocess
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile


def info(path):
    with Path(path).open('rb') as stream:
        elf = ELFFile(stream)
        assert elf['e_machine'] == 'EM_AARCH64' and elf['e_type'] == 'ET_DYN'
        dynamic = elf.get_section_by_name('.dynamic')
        tags = tuple(dynamic.iter_tags())
        symbols = elf.get_section_by_name('.dynsym')
        exports = {s.name: s['st_info']['type'] for s in symbols.iter_symbols()
                   if s.name and s['st_shndx'] != 'SHN_UNDEF' and s['st_info']['bind'] == 'STB_GLOBAL'
                   and s['st_other']['visibility'] in ('STV_DEFAULT', 'STV_PROTECTED')}
        return ({tag.soname for tag in tags if tag.entry.d_tag == 'DT_SONAME'},
                {tag.needed for tag in tags if tag.entry.d_tag == 'DT_NEEDED'},
                {tag.entry.d_tag for tag in tags if tag.entry.d_tag in ('DT_RPATH', 'DT_RUNPATH')}, exports)


old, new = map(info, sys.argv[1:])
assert new[0] == old[0] == {'librootdev.so.1'} and not new[2], new[:3]
assert new[1] <= old[1] and new[3] == old[3], (old, new)
asm = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn', sys.argv[2]], text=True)
assert not re.search(r'^\s*[\da-f]+:\s+(?:ldapur|stlur|ldapr|xpaci|xpacd)\w*\b', asm, re.M)
print(f'ARMv8.2-A librootdev: {len(new[3])} public symbols retained; SONAME unchanged')
PY
sha256sum "$work/stage/librootdev.so.1.0"
printf 'Validated rootdev lab library: %s/stage/librootdev.so.1.0\n' "$work"
