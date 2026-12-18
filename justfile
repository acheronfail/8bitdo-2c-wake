_default:
    @just --list --unsorted

# Identify all idle receivers and show USB wake support and host settings.
status:
    @python3 -B receiver.py status

# Read the receiver twice and save a new private factory backup.
backup file:
    python3 -B receiver.py backup -- {{quote(file)}}

# Build and test a .wake.bin image offline from a factory backup.
build backup:
    python3 -B receiver.py build -- {{quote(backup)}}

# Rebuild from the factory backup and write the matching receiver.
[confirm("Flash the receiver? Keep the controller off and USB power connected. [y/N]")]
flash backup:
    python3 -B receiver.py flash --write -- {{quote(backup)}}

# Test and build the experimental auto-off firmware offline.
build-v3 backup:
    python3 -B receiver.py build-v3 -- {{quote(backup)}}

# Upgrade a v2 receiver to experimental v3 using its factory backup.
[confirm("Write experimental v3 to the connected v2 receiver? [y/N]")]
upgrade-v3 backup:
    python3 -B receiver.py upgrade-v3 --write -- {{quote(backup)}}

# Return a v3 receiver to v2 using its factory backup.
[confirm("Roll back the connected v3 receiver to v2? [y/N]")]
rollback-v3 backup:
    python3 -B receiver.py rollback-v3 --write -- {{quote(backup)}}

# Enable wake on all compatible receivers across ports and reboots (requires sudo).
install-udev:
    sudo sh install-udev.sh

# Allow wake on this USB port until reboot (requires sudo).
enable-wake:
    sudo sh enable-wake.sh

# Restore a matching v2 receiver to stock. Roll v3 back to v2 first.
[confirm("Restore stock firmware? Keep the controller off and USB power connected. [y/N]")]
restore backup:
    python3 -B receiver.py restore --write -- {{quote(backup)}}

# Run the offline tests with simulated flash memory.
test:
    python3 -B -m unittest
