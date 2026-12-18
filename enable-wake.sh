#!/bin/sh
# Reapply wake on re-enumeration of this USB port until reboot.
set -eu
[ "$(id -u)" = 0 ] || { echo "Run with sudo" >&2; exit 1; }
port=
for p in /sys/bus/usb/devices/*; do
    [ -r "$p/idVendor" ] && [ "$(cat "$p/idVendor")" = 2dc8 ] || continue
    case "$(cat "$p/idProduct")" in 301c|310a) ;; *) continue ;; esac
    [ -z "$port" ] || { echo "Connect only one receiver" >&2; exit 1; }
    port=${p##*/}
done
[ -n "$port" ] || { echo "No receiver found" >&2; exit 1; }
p=/sys/bus/usb/devices/$port
[ "$(cat "$p/bmAttributes")" = a0 ] || { echo "Receiver does not advertise wake" >&2; exit 1; }
mkdir -p /run/udev/rules.d
r=/run/udev/rules.d/99-2c-$port-wake-test.rules
rule="ACTION==\"add\", SUBSYSTEM==\"usb\", KERNEL==\"$port\", ATTR{idVendor}==\"2dc8\", ATTR{idProduct}==\"301c|310a\", ATTR{bmAttributes}==\"a0\", ATTR{power/wakeup}=\"enabled\""
if [ -e "$r" ]; then
    [ "$(cat "$r")" = "$rule" ] || { echo "Existing rule differs" >&2; exit 1; }
else
    (set -C; printf '%s\n' "$rule" > "$r")
fi
udevadm control --reload-rules
echo enabled > "$p/power/wakeup"
cat "$p/power/wakeup"
