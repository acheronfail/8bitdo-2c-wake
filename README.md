# 8BitDo Ultimate 2C Wake

Press **Home** to wake your Steam Machine or Linux PC. With **Wake v3**, the controller also turns itself off a few seconds after the PC goes to sleep.

This project patches the **2.4 GHz USB receiver** for the 8BitDo Ultimate 2C Wireless. The controller keeps its original firmware.

| Feature | Wake v2 | Wake v3 |
| --- | :---: | :---: |
| Wake the PC with a fresh **Home** press | ✓ | ✓ |
| Ignore D-pad presses and radio reconnects during sleep | ✓ | ✓ |
| Keep the USB connection when the controller turns off | ✓ | ✓ |
| Turn off the controller automatically on battery | — | ✓ |

Both versions are experimental. We tested Home wake on a Steam Machine using both the power button and Steam’s Sleep menu to suspend it.

## Before you flash

- You need Linux, Python 3.10+, [just](https://github.com/casey/just) and read/write access to the receiver’s `hidraw` device in normal and updater modes.
- The tool supports the tested **1.00** receiver firmware. It checks the bootloader and application before writing.

> [!WARNING]
> A failed write can brick the receiver. Keep the PC awake and USB power connected until each write reports `running bank verified`. Hardware recovery and suspend power draw are unverified.

## Check your receivers

Turn off the controllers and run `just status` from the repo. Multiple receivers can stay plugged in for this check.

```text
Port       Mode       USB wake         Firmware
1-2        idle       disabled         Wake v3 (1.00)
5-1        idle       enabled          Wake v2 (1.00)
```

Stock, v2 and v3 all report 1.00, so `just status` identifies the firmware by its SHA-256 hash. If wake is `disabled`, Linux has switched it off for that port.

## Install

Turn off the controller and plug in **one receiver at a time**. Use a unique backup filename for each receiver. Keep a private copy of the original backup, which contains pairing and calibration data.

1. **Install v2 from stock.** The backup command compares two full reads. The flash command builds and tests v2 before writing.

   ```sh
   just backup pad1.bin
   just flash pad1.bin
   ```

2. **Upgrade v2 to v3** for automatic shutdown. Use the same factory backup. Skip this step to keep the usual controller timeout.

   ```sh
   just upgrade-v3 pad1.bin
   ```

3. **Enable USB wake** on the PC you want to wake. This uses `sudo` and applies to the current port until reboot. Repeat after rebooting or moving the receiver.

   ```sh
   just enable-wake
   ```

Once you see `enabled`, turn on the controller, put the PC to sleep and wait 15 seconds. Press Home and allow a few seconds for controls to return.

> [!NOTE]
> After 300 ms of USB suspend, v3 stops replying to normal radio reports so the controller powers down. The receiver keeps listening for Home. USB runtime autosuspend can also trigger this while the PC is awake.

## Roll back

Turn off the controller and connect only the matching receiver. To go from v3 to stock, run both commands in order.

| From | To | Command |
| --- | --- | --- |
| v3 | v2 | `just rollback-v3 pad1.bin` |
| v2 | Stock | `just restore pad1.bin` |

Rollback requires an exact match. If a write fails, keep the receiver powered and save the error. A partial write needs separate recovery.

## Offline tools

Run `just` to list commands. `just test` runs the tests with simulated flash. To build without USB access, use `just build pad1.bin` for v2 or `just build-v3 pad1.bin` for v3. Keep generated images private.

## Thanks

- [Ultimate 2C Toolkit](https://github.com/arithon-f/8bitdo-ultimate-2c-toolkit) for the receiver backup and update protocol.
- [8BitDo 2C reverse-engineering workbench](https://github.com/jgus-org/8bitdo-2c-re-flake) for the stock firmware references and checksums.
- [OpenTC32](https://github.com/HackSucks/OpenTC32) for the processor instruction reference.
- [Telink platform SDK](https://github.com/telink-semi/tc_platform_sdk) for the USB register definitions.
- [Linux xpad driver](https://github.com/torvalds/linux/blob/master/drivers/input/joystick/xpad.c) for the Guide button mapping.
