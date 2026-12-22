#!/bin/sh
# Resumable re-read: relaunch the fetch until it reaches the stop time, so a dropped BLE link just continues.
# Usage: re/refetch.sh <WhoopProbe.app> <venv-site-packages> <out> "<start>" "<stop>" [restore]
#   restore: `saved` (default) puts trim back where the first fetch found it; `none` leaves it at the end of the span, for
#   every span but the last of a batch into the same <out>; PAGE:WRAP sets it explicitly.
# Exit 0 only when the span was read and, unless `none`, trim was seen back in place.
set -eu
APP=$1; SP=$2; OUT=$3; START=$4; STOP=$5; RESTORE=${6:-saved}
HERE=$(cd "$(dirname "$0")" && pwd)
LOG=$OUT/run.log
DONE="restored to"; [ "$RESTORE" = none ] && DONE="reached stop"
mkdir -p "$OUT"
: > "$LOG"  # markers from an earlier run must not count for this one
for attempt in $(seq 1 40); do
  set -- fetch --span "$START" "$STOP" --out "$OUT"
  [ "$RESTORE" = none ] || set -- "$@" --restore "$RESTORE"
  # Resume only after this run moved trim into the span; before that, trim still marks what the official app has read.
  if grep -q "^seek sent" "$LOG"; then set -- "$@" --resume; fi
  open -W --stdout "$LOG" --stderr "$LOG" --env PYTHONPATH="$SP" "$APP" --args "$HERE/probe_read_pointer.py" "$@" || true
  if grep -q "^$DONE" "$LOG"; then echo "done on attempt $attempt"; exit 0; fi
  if grep -q "^refused\|^trim not restored" "$LOG"; then break; fi
  echo "attempt $attempt ended early; retrying"; sleep 5
done
echo "failed; see $LOG" >&2
[ ! -f "$OUT/trim_before.json" ] || echo "trim may still be moved: run probe_read_pointer.py backfill --undo saved --out $OUT" >&2
exit 1
