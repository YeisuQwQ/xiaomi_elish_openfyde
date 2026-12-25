path = "/home/yeisu/chromaos-port/platform2-build/libchrome/base/trace_event/builtin_categories.h"
with open(path, "r") as f:
    lines = f.readlines()

insert_after = None
for i, line in enumerate(lines):
    if line.startswith('#include "build/build_config.h"'):
        insert_after = i
        break

if insert_after is None:
    raise SystemExit("anchor not found")

lines.insert(insert_after + 1, "\n#if BUILDFLAG(ENABLE_BASE_TRACING)\n")

end_idx = None
for i, line in enumerate(lines):
    if "PERFETTO_USE_CATEGORIES_FROM_NAMESPACE(base);" in line:
        end_idx = i
        break

if end_idx is None:
    raise SystemExit("end marker not found")

lines.insert(end_idx + 1, "\n#endif\n")

with open(path, "w") as f:
    f.writelines(lines)

print("done, total lines:", len(lines))
