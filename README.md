# 8BitDo Ultimate 2C Wake

Press **Home** on your 8BitDo Ultimate 2C Wireless to wake a Steam Machine or Linux PC. When the PC sleeps, the controller turns off within a few seconds.

Wake patches the **2.4 GHz USB receiver**. The controller keeps its original firmware.

| While the PC sleeps | Stock 1.00 | Wake v3 |
| --- | --- | --- |
| USB remote wake | Unsupported | Fresh **Home** press only |
| Controller disconnects or reconnects | USB mode change can wake the PC | USB mode stays the same until resume |
| Controller running on battery | Normal idle timeout | Turns off after a few seconds |

Wake is experimental. We tested sleep from the power button and Steam’s Sleep menu on a Steam Machine. D-pad presses and radio reconnects alone do not send a wake signal.

## Before you flash

- You need Linux, Python 3.10+, [just](https://github.com/casey/just) and read/write access to the receiver’s `hidraw` device in normal and updater modes.
- The tool supports the tested **1.00** receiver firmware. It checks the bootloader and application before writing.

> [!WARNING]
> A failed write can brick the receiver. Keep the PC awake and USB power connected until each write reports `running bank verified`. Hardware recovery and suspend power draw are unverified.

## Check your receivers

Turn off the controllers and run `just status` from the repo. Multiple receivers can stay plugged in for this check.

```text
Port       Mode       USB wake         Firmware
1-2        idle       unsupported      Stock 1.00
5-1        idle       enabled          Wake v3 (1.00)
```

Stock and Wake both report 1.00, so `just status` identifies the firmware by its SHA-256 hash. If wake is `disabled`, [enable USB wake](#enable-usb-wake) on the PC. If it says `unsupported`, the receiver does not advertise USB wake.

## Install

For firmware changes, turn off the controller and plug in **one receiver at a time**. Use a unique backup filename for each receiver. Keep a private copy of the original backup, which contains pairing and calibration data.

`just backup` reads the receiver twice and checks that the copies match. `just flash` builds and tests Wake from that backup, then writes it directly to the matching stock receiver.

```sh
just backup pad1.bin
just flash pad1.bin
```

## Enable USB wake

Plug in all your receivers and turn off the controllers. Run these commands once on the PC you want to wake.

```sh
just install-udev
just status
```

Check that each patched receiver shows `enabled`. The installer uses `sudo` to load [a udev rule](99-8bitdo-2c-wake.rules) that applies immediately and after every reboot. It covers all ports in both idle and gamepad modes. The rule checks the USB IDs and wake capability, skipping stock 1.00 and the updater.

If the PC has no `just`, run `sudo sh install-udev.sh` from the repo. The installer prints each matching port’s wake setting.

To try wake on one port until reboot, connect a single patched receiver and run `just enable-wake` instead.

Once you see `enabled`, turn on the controller, put the PC to sleep and wait 15 seconds. Press Home and allow a few seconds for controls to return.

> [!NOTE]
> After 300 ms of USB suspend, Wake stops replying to normal radio reports so the controller powers down. The receiver keeps listening for Home. USB runtime autosuspend can also trigger this while the PC is awake.

## Roll back

To remove the persistent wake rule for **all receivers**, run the following on the PC, then reconnect the receivers or reboot to reset their current wake settings.

```sh
sudo rm /etc/udev/rules.d/99-8bitdo-2c-wake.rules
sudo udevadm control --reload-rules
```

### Restore firmware

Turn off the controller and connect only the matching receiver. Restore stock directly from its original backup.

```sh
just restore pad1.bin
```

Rollback requires an exact match. If a write fails, keep the receiver powered and save the error. A partial write needs separate recovery.

## Offline tools

Run `just` to list commands. `just test` runs the tests with simulated flash. To build without USB access, run `just build pad1.bin`. Keep generated images private.

## Thanks

- [Ultimate 2C Toolkit](https://github.com/arithon-f/8bitdo-ultimate-2c-toolkit) for the receiver backup and update protocol.
- [8BitDo 2C reverse-engineering workbench](https://github.com/jgus-org/8bitdo-2c-re-flake) for the stock firmware references and checksums.
- [OpenTC32](https://github.com/HackSucks/OpenTC32) for the processor instruction reference.
- [Telink platform SDK](https://github.com/telink-semi/tc_platform_sdk) for the USB register definitions.
- [Linux xpad driver](https://github.com/torvalds/linux/blob/master/drivers/input/joystick/xpad.c) for the Guide button mapping.
