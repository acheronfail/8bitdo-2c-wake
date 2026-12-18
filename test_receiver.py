"""Exercise the updater with synthetic flash in memory. No USB hardware needed."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import receiver
import transport as usb
from firmware import SIZE, A, Z, validate


class WriterTests(unittest.TestCase):
    def setUp(self):
        self.memory = bytearray(b"\xff" * SIZE)
        self.memory[A + 8 : A + 12] = b"KNLT"
        self.source = bytes(self.memory)
        target = self.memory.copy()
        target[A + 46 : Z] = b"X" * (Z - A - 46)
        self.target = bytes(target)
        self.writes = []
        for name, fn in [
            ("bootread", self.read),
            ("tx", self.write),
            ("log", lambda *args: None),
        ]:
            stub = patch.object(usb, name, fn)
            stub.start()
            self.addCleanup(stub.stop)

    def read(self, fd, address, n, ident=False):
        if ident:
            return b"\x1c\x30"
        return bytes(self.memory[address : address + n])

    def write(self, fd, address, block=None):
        self.writes.append(address)
        if block is None:
            self.assertEqual(address, A)
            self.memory[A:Z] = b"\xff" * (Z - A)
        else:
            self.assertTrue(
                A <= address and address + len(block) <= Z and 0 < len(block) <= 46
            )
            self.memory[address : address + len(block)] = block

    def test_round_trip(self):
        for original, goal in [(self.source, self.target), (self.target, self.source)]:
            usb.program(None, original, goal)
            self.assertEqual(self.memory, goal)
            self.assertEqual(self.writes[-1], A)

    def test_direct_flash_and_restore(self):
        with patch.object(receiver, "build", return_value=self.target) as build:
            for action, expected in [("flash", self.target), ("restore", self.source)]:
                source, goal = receiver.images(self.source, action)
                usb.program(None, source, goal)
                self.assertEqual(self.memory, expected)
                build.assert_called_with(self.source)

    def test_unknown_transition_stops_before_build(self):
        with patch.object(receiver, "build") as build:
            with self.assertRaisesRegex(RuntimeError, "unknown transition"):
                receiver.images(self.source, "unknown")
            build.assert_not_called()

    def test_mismatch_stops_before_erase(self):
        for offset in (0, A + 500, Z + 1, 0x1E005, 0x1F000):
            with self.subTest(offset=offset):
                self.memory[offset] ^= 1
                with self.assertRaises(RuntimeError):
                    usb.program(None, self.source, self.target)
                self.assertFalse(self.writes)
                self.memory[offset] ^= 1

    def test_corruption_leaves_header_blank(self):
        def corrupt(fd, address, block=None):
            self.write(fd, address, block)
            if address == A + 46:
                self.memory[address] ^= 1

        with (
            patch.object(usb, "tx", corrupt),
            self.assertRaisesRegex(RuntimeError, "body mismatch"),
        ):
            usb.program(None, self.source, self.target)
        self.assertEqual(self.memory[A : A + 46], b"\xff" * 46)

    def test_protected_region(self):
        with self.assertRaisesRegex(RuntimeError, "protected region"):
            usb.program(None, self.source, self.target[:-1] + b"X")
        self.assertFalse(self.writes)


class InputTests(unittest.TestCase):
    def test_unknown_firmware(self):
        for data in (b"", bytes(SIZE)):
            with self.assertRaises(ValueError):
                validate(data)

    def test_backup_never_overwritten(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "backup.bin"
            path.write_bytes(b"original")
            with self.assertRaises(FileExistsError):
                receiver.save(path, b"new")
            self.assertEqual(path.read_bytes(), b"original")

    def test_ambiguous_receiver(self):
        with (
            TemporaryDirectory() as directory,
            patch.object(usb, "USB", Path(directory)),
        ):
            for name in ("1-3", "5-1"):
                port = usb.USB / name
                port.mkdir()
                (port / "idVendor").write_text("2dc8")
                (port / "idProduct").write_text("301c")
            with self.assertRaisesRegex(RuntimeError, "exactly one"):
                usb.find_port({"301c"})


if __name__ == "__main__":
    unittest.main()
