# 8BitDo Ultimate 2C Wake

Press **Home** on an Ultimate 2C Wireless controller to wake a sleeping Linux PC through its 2.4 GHz USB receiver.

Tested on one Steam Machine with a factory **1.00** receiver. Home worked with the controller off or already connected. The D-pad and a radio reconnect left the Machine asleep.

**Experimental.** A failed flash can brick the receiver. Hardware recovery and suspend current are unverified. The build accepts only the tested bootloader and application. It needs your receiver’s own backup.

## Flash one receiver

Use Linux with Python 3.10+ and read/write access to the receiver’s `hidraw` device in both normal and updater modes. Run these commands from the repo on the computer holding the receiver.

1. **Back up.** Turn the controller off. Plug in just one 2C receiver. Give each receiver a different filename and keep a private copy of its backup.

   ```sh
   python3 receiver.py backup pad1.bin
   python3 receiver.py build pad1.bin
   ```

   The tool compares two full reads. The offline build runs the firmware tests and writes `pad1.wake.bin`. Both files contain device-specific data.

2. **Flash.** Keep power connected and prevent sleep until you see `running bank verified`. The command rebuilds from the **original backup**, checks the entire receiver before erasing, and writes only the application bank.

   ```sh
   python3 receiver.py flash pad1.bin --write
   ```

3. **Enable wake** on the Linux PC you want to wake. Keep the receiver in this port. Run the helper again after reboot or changing ports.

   ```sh
   sudo sh enable-wake.sh
   ```

   Look for `enabled`. Put the PC to sleep, wait 15 seconds, then press Home. Allow a few seconds for controls to return.

## Restore stock

Turn the controller off and connect only the matching receiver running this patch.

```sh
python3 receiver.py restore pad1.bin --write
```

Restore requires an exact match. If a write fails, keep the receiver powered and save the error. A partial write needs separate recovery.

## Development

Run `python3 -m unittest` for offline tests with simulated flash. [wake.py](wake.py) emits the TC32 patch. [exercise.py](exercise.py) checks USB requests and suspend behaviour during each build.

Thanks to the [Ultimate 2C Toolkit](https://github.com/arithon-f/8bitdo-ultimate-2c-toolkit/blob/3db6943097d5dde54fec1670d11e3f38d5cb73ff/u2c_customfw/ops/dongle.py) for documenting the receiver updater protocol.
