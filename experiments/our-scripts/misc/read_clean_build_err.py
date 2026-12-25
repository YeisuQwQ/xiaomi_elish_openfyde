from pathlib import Path
lines = Path('/tmp/clean-public-738-build.log').read_text(errors='replace').splitlines()
print('total lines:', len(lines))
for l in lines[:90]:
    print(l)
for l in lines:
    if any(k in l.lower() for k in ('error', 'no such', 'cannot', 'fatal', 'conf:')):
        print('ERR LINE:', l)
