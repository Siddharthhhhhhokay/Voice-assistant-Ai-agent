#!/bin/bash
# Heartbeat for a background eval. Usage: scripts/watch_eval.sh <pid> <logfile> [interval_seconds]
# Watches by PID (kill -0), never by process name, so the watcher cannot match itself.
pid="$1"; log="$2"; every="${3:-60}"
[ -n "$pid" ] && [ -n "$log" ] || { echo "usage: $0 <pid> <logfile> [seconds]" >&2; exit 2; }
while kill -0 "$pid" 2>/dev/null; do
  echo "$(date +%H:%M:%S) eval pid $pid still running" >> "$log"
  sleep "$every"
done
echo "$(date +%H:%M:%S) eval pid $pid finished" >> "$log"
