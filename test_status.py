"""Exercise status without connecting to hardware."""
import io
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

import receiver
import transport as usb
from firmware import STOCK, WAKE, WAKE_V3, A, Z


class StatusTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.object(usb, "USB", Path(directory)))
        self.output = stack.enter_context(redirect_stdout(io.StringIO()))

    def port(self, name, pid="301c", wake=None):
        path = usb.USB / name
        path.mkdir()
        (path / "idVendor").write_text("2dc8")
        (path / "idProduct").write_text(pid)
        (path / "bmAttributes").write_text("a0" if wake else "80")
        if wake:
            (path / "power").mkdir()
            (path / "power/wakeup").write_text(wake)

    def test_two_receivers(self):
        self.port("5-1", wake="enabled")
        self.port("1-2")
        with (
            patch.object(usb, "channel") as channel,
            patch.object(usb, "readspan") as read,
            patch.object(usb, "digest", side_effect=[STOCK, WAKE]),
        ):
            receiver.status()
        fd = channel.return_value.__enter__.return_value
        self.assertEqual(read.call_args_list, [call(fd, usb.readapp, A, Z - A)] * 2)
        self.assertEqual(
            [c.args[0].name for c in channel.call_args_list], ["1-2", "5-1"]
        )
        self.assertRegex(self.output.getvalue(), r"1-2.*unsupported.*Stock 1.00")
        self.assertRegex(self.output.getvalue(), r"5-1.*enabled.*Wake v2")

    def test_distinguish_v2_and_v3(self):
        self.port("1-2", wake="disabled")
        self.port("5-1", wake="enabled")
        with (
            patch.object(usb, "channel"),
            patch.object(usb, "readspan"),
            patch.object(usb, "digest", side_effect=[WAKE_V3, WAKE]),
        ):
            receiver.status()
        self.assertRegex(self.output.getvalue(), "1-2.*disabled.*Wake v3")
        self.assertRegex(self.output.getvalue(), "5-1.*enabled.*Wake v2")

    def test_active_and_updater_are_not_probed(self):
        self.port("5-1", "310a", "disabled")
        self.port("1-2", "3208")
        with patch.object(usb, "channel") as channel:
            receiver.status()
            channel.assert_not_called()
        self.assertRegex(self.output.getvalue(), "gamepad.*disabled.*Turn off")
        self.assertRegex(self.output.getvalue(), "updater.*Unchecked")

    def test_unreadable_port_does_not_hide_unknown_firmware(self):
        self.port("1-2")
        self.port("5-1", wake="enabled")
        with (
            patch.object(usb, "channel"),
            patch.object(usb, "readspan", side_effect=[PermissionError(), b"other"]),
            self.assertRaises(SystemExit) as failure,
        ):
            receiver.status()
        self.assertEqual(failure.exception.code, 1)
        self.assertRegex(self.output.getvalue(), "1-2.*Unreadable")
        self.assertRegex(self.output.getvalue(), "5-1.*enabled.*Unknown")

    def test_no_receivers(self):
        receiver.status()
        self.assertIn("No 8BitDo receivers", self.output.getvalue())
