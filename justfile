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

# Allow wake on this USB port until reboot (requires sudo).
enable-wake:
    sudo sh enable-wake.sh

# Write the original firmware back to the matching patched receiver.
[confirm("Restore stock firmware? Keep the controller off and USB power connected. [y/N]")]
restore backup:
    python3 -B receiver.py restore --write -- {{quote(backup)}}

# Run the offline tests with simulated flash memory.
test:
    python3 -B -m unittest
