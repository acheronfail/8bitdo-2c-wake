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

# Install Wake directly on the matching stock receiver.
[confirm("Flash the receiver? Keep the controller off and USB power connected. [y/N]")]
flash backup:
    python3 -B receiver.py flash --write -- {{quote(backup)}}

# Enable wake on all compatible receivers across ports and reboots (requires sudo).
install-udev:
    sudo sh install-udev.sh

# Allow wake on this USB port until reboot (requires sudo).
enable-wake:
    sudo sh enable-wake.sh

# Restore the matching Wake receiver to stock.
[confirm("Restore stock firmware? Keep the controller off and USB power connected. [y/N]")]
restore backup:
    python3 -B receiver.py restore --write -- {{quote(backup)}}

# Run the offline tests with simulated flash memory.
test:
    python3 -B -m unittest
