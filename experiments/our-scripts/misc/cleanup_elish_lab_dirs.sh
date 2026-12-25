set -euo pipefail
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
dest=/mnt/e/AI2/tmp/elish-r150-lab-logs
mkdir -p "$dest"
for d in ab-chrome-debug-f3bde23h ab-chrome-diag-351ot9gg ab-chrome-swift-ysoew2j1; do
    src="$lab/$d"
    [[ -d "$src" && "$(realpath -e -- "$src")" == "$src" ]]
    mkdir -p "$dest/$d"
    find "$src" -maxdepth 2 -type f \( -name '*.json' -o -name '*.log' \) -size -20M -exec cp -a {} "$dest/$d/" \;
    rm -rf -- "$src"
done
df -h /home/yeisu | tail -1
