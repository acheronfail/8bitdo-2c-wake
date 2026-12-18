# 8BitDo Ultimate 2C Wake

Wake your Steam Machine or Linux PC with **Home** on an 8BitDo Ultimate 2C Wireless controller.

To prevent unwanted wakeups when the controller disconnects or reconnects, this patch makes the **2.4 GHz USB receiver** request wake only on a fresh Home press.

On one Steam Machine, Home worked with the controller off or already connected. The PC stayed asleep through D-pad presses, a radio reconnect and the controller’s automatic shutoff.

## Before you start

- **Experimental.** A failed flash can brick the receiver. Hardware recovery and power draw during sleep are unverified.
- Tested with receiver firmware **1.00**. The tool rejects unfamiliar bootloaders and applications.
- Use Linux with Python 3.10+, [just](https://github.com/casey/just) and read/write access to the receiver’s `hidraw` device in both normal and updater modes.

## Check your receivers

Turn off the controllers and run `just status`. You can leave multiple receivers plugged in.

```text
Port       Mode       USB wake         Firmware
1-2        idle       unsupported      Stock 1.00
5-1        idle       enabled          Wake v2 (1.00)
```

The check reads the application and compares its SHA-256 with known builds. Both builds report version 1.00. If wake is `disabled`, the receiver supports it but Linux has it switched off.

## Flash one receiver

Turn off the controller and plug in one receiver. Run `just` in the repo on that computer to list all commands.

1. **Back up the receiver.** Use a different filename for each receiver. Store a private copy somewhere safe.

   ```sh
   just backup pad1.bin
   ```

2. **Flash from the original backup.** This builds and tests the patch, checks the receiver against its backup and writes only the application. Keep USB power connected and the PC awake until you see `running bank verified`.

   ```sh
   just flash pad1.bin
   ```

3. **Enable wake** on the PC you want to wake. Repeat after a reboot or a change of USB port.

   ```sh
   just enable-wake
   ```

   Once you see `enabled`, put the PC to sleep, wait 15 seconds and press Home. Allow a few seconds for controls to return.

## Restore stock

Turn off the controller and connect only the matching patched receiver.

```sh
just restore pad1.bin
```

Restore requires an exact match. If a write fails, keep the receiver powered and save the error. A partial write needs separate recovery.

## Offline commands

- `just build pad1.bin` builds and tests `pad1.wake.bin` without touching USB. Both files contain private receiver data.
- `just test` runs the tests with simulated flash memory.

## Thanks

- [Ultimate 2C Toolkit](https://github.com/arithon-f/8bitdo-ultimate-2c-toolkit) for the receiver backup and update protocol.
- [8BitDo 2C reverse-engineering workbench](https://github.com/jgus-org/8bitdo-2c-re-flake) for the stock firmware references and checksums.
- [OpenTC32](https://github.com/HackSucks/OpenTC32) for the processor instruction reference.
- [Telink platform SDK](https://github.com/telink-semi/tc_platform_sdk) for the USB register definitions.
- [Linux xpad driver](https://github.com/torvalds/linux/blob/master/drivers/input/joystick/xpad.c) for the Guide button mapping.
