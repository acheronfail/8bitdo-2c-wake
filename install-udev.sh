#!/bin/sh
# Install once per PC, including when no receivers are attached.
set -eu
[ "$(id -u)" = 0 ] || { echo "Run with sudo" >&2; exit 1; }
cd "$(dirname "$0")"
rule=99-8bitdo-2c-wake.rules
dest=/etc/udev/rules.d/$rule
if [ -L "$dest" ] || [ -e "$dest" ]; then
    [ ! -L "$dest" ] && [ -f "$dest" ] && cmp -s "$rule" "$dest" || {
        echo "Refusing to overwrite $dest. Check the existing rule first." >&2
        exit 1
    }
else
    install -D -m 0644 "$rule" "$dest"
fi
udevadm control --reload-rules
echo "Loaded $dest"

# Replay add only for matching devices. Check that udev applied the rule.
for p in /sys/bus/usb/devices/*; do
    [ -r "$p/idVendor" ] && [ "$(cat "$p/idVendor")" = 2dc8 ] || continue
    case "$(cat "$p/idProduct")" in 301c|310a) ;; *) continue ;; esac
    [ "$(cat "$p/bmAttributes")" = a0 ] || continue
    udevadm trigger --action=add --settle --subsystem-match=usb --sysname-match="${p##*/}"
    state=$(cat "$p/power/wakeup")
    echo "${p##*/} USB wake: $state"
    [ "$state" = enabled ] || exit 1
done
