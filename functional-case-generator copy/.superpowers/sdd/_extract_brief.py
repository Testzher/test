import re, sys
from pathlib import Path
plan = Path(sys.argv[1])
n = sys.argv[2]
out = Path(sys.argv[3])
text = plan.read_text(encoding="utf-8")
lines = text.splitlines(keepends=True)
pat = re.compile(rf"^###\s+任务\s*{n}[：:]")
end = re.compile(r"^###\s+任务\s*\d+")
started = False
buf = []
for line in lines:
    if not started:
        if pat.match(line):
            started = True
            buf.append(line)
        continue
    if end.match(line):
        break
    buf.append(line)
if not buf:
    raise SystemExit(f"task {n} not found")
out.write_text("".join(buf), encoding="utf-8")
print(f"wrote {out}: {len(buf)} lines")
