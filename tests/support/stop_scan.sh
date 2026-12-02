# The text tests/gate.sh sends a claimed machine through the agent's run.sh when a signal stops the gate (its
# `finish`, stop_scan): not run as a script of its own. It ends the processes of the shard THIS claim started there:
# those whose environment holds the marker the shard's runner recorded (out/gate/remote-run, the REMOTE_RUN the agent's
# run.sh exports to a command and its descendants), and only where that marker is this claim's own: the agent's
# REMOTE_RUN is `<its REMOTE_CLAIM>-<digits>`, so a marker of another form is another claim's (a gate before this one,
# alive or not, or another gate on the pool) and nothing of it is signalled.
# It prints `found <pid> <command line>` for each process it ends (TERM, then KILL after 10 s), `left <pid> <command
# line>` for each still there, and `scanned` at the end; `no marker` alone where no runner recorded one, `not of this
# claim: <marker>` alone for a marker of another claim. Its code holds no single quote (tests/gate.sh sends it without
# these comments, through the agent's quoting). A scan is one only where it ran: grep's status past 2 (1 none
# found, 2 an environment it could not read, of a process gone or another user's) fails it, and so does a scan that
# does not find the processes of its own marker (grep's own among them); `the scan failed: <why>` then, exit 1.
m=$(cat out/gate/remote-run 2> /dev/null)
[ -n "$m" ] || { echo "no marker"; exit 0; }
failed() { echo "the scan failed: $1"; exit 1; }
[ -n "$REMOTE_CLAIM" ] || failed "no claim of its own (REMOTE_CLAIM) to hold the marker to"
case ${m#"$REMOTE_CLAIM"-} in
  "$m" | "" | *[!0-9]*) echo "not of this claim: $m"; exit 0 ;;
esac
[ -n "$REMOTE_RUN" ] && [ "$REMOTE_RUN" != "$m" ] || failed "no marker of its own to check it by"
scan() { local f; f=$(grep -l -s -z -x -F -e "REMOTE_RUN=$1" /proc/[0-9]*/environ); [ $? -le 2 ] || return 1; echo "$f" | sed -n "s|^/proc/\([0-9]*\)/environ$|\1|p"; }
own=$(scan "$REMOTE_RUN") || failed "grep did not run"
[ -n "$own" ] || failed "no process of its own marker found"
found=$(scan "$m") || failed "grep did not run"
for p in $found; do echo "found $p $(tr "\000" " " < /proc/$p/cmdline 2> /dev/null)"; done
[ -z "$found" ] || kill -TERM $found 2> /dev/null
for i in 1 2 3 4 5 6 7 8 9 10; do rest=$(scan "$m") || failed "grep did not run"; [ -n "$rest" ] || break; sleep 1; done
left=$(scan "$m") || failed "grep did not run"
[ -z "$left" ] || { kill -KILL $left 2> /dev/null; sleep 1; left=$(scan "$m") || failed "grep did not run"; }
for p in $left; do echo "left $p $(tr "\000" " " < /proc/$p/cmdline 2> /dev/null)"; done
echo scanned
