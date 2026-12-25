#!/bin/bash
cd /home/yeisu/chromaos-port/platform2-build/libchrome
echo "=== git status short (tracing-related) ==="
git status --short | grep -i tracing | head -20
echo "=== git ls-files base/trace_event (tracing named) ==="
git ls-files base/trace_event | grep -E 'tracing|stub' | head
echo "=== git diff BUILD.gn around tracing_buildflags ==="
git diff BUILD.gn | grep -n 'ENABLE_BASE_TRACING\|tracing_buildflags\|USE_PERFETTO' | head -20
echo "=== current tracing_buildflags block ==="
grep -n 'buildflag_header("tracing_buildflags")' -A 12 BUILD.gn
echo "=== git show HEAD:BUILD.gn tracing block ==="
git show HEAD:BUILD.gn | grep -n 'buildflag_header("tracing_buildflags")' -A 12
echo "=== does HEAD have base_tracing.h? ==="
git ls-tree HEAD base/trace_event/ | grep -E 'base_tracing|trace_event_stub' | head
