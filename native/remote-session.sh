#!/system/bin/sh
# Run from a dedicated directory with the verified upstream binaries.
set -e
dir=${0%/*}
port=39167
lock=/data/local/tmp/gemini-echo-session.lock
locked=0
firewall=0
restore=0
daemon=
tunnel=

cleanup() {
    for child in "$tunnel" "$daemon"; do
        [ -n "$child" ] || continue
        kill "$child" 2>/dev/null || :
        for attempt in 1 2 3 4 5 6 7 8 9 10; do
            kill -0 "$child" 2>/dev/null || break
            sleep 0.2
        done
        kill -KILL "$child" 2>/dev/null || :
        wait "$child" 2>/dev/null || :
    done
    if [ "$restore" = 1 ]; then start puffin || :; fi
    if [ "$firewall" = 1 ]; then
        iptables -D INPUT ! -i lo -p tcp --dport "$port" -j DROP || :
    fi
    if [ "$locked" = 1 ]; then rmdir "$lock" || :; fi
}

trap cleanup EXIT
trap 'exit 0' INT TERM
mkdir "$lock"
locked=1
test "$(getprop init.svc.puffin)" = running
test -s "$dir/secrets/tunnel.json"
iptables -I INPUT 1 ! -i lo -p tcp --dport "$port" -j DROP
firewall=1
iptables -C INPUT ! -i lo -p tcp --dport "$port" -j DROP
restore=1
stop puffin
for attempt in 1 2 3 4 5; do
    if [ "$(getprop init.svc.puffin)" = stopped ]; then break; fi
    sleep 0.2
done
test "$(getprop init.svc.puffin)" = stopped
export HASSMIC_STATE="$dir/state"
cd "$dir"
"$dir/runas" puffin aipc,audio,system,inet,shell,input "$dir/hassmic" \
    -P wyoming -p "$port" -D -w remote -n "Gemini Echo" -E -L -V -B -W 0 -z 0 -o 0 -a 0 -i 0 </dev/null &
daemon=$!
"$dir/gemini-echo-tunnel" "$dir/secrets/tunnel.json" </dev/null &
tunnel=$!
while kill -0 "$daemon" 2>/dev/null && kill -0 "$tunnel" 2>/dev/null; do
    sleep 2
done
exit 1
