"""Check common code regions without pinning a particular receiver's private data."""

from hashlib import sha256

from exercise import check
from recovery import ensure, test
from wake import make

A, Z, SIZE = 0x6000, 0x10000, 0x20000
LOADER = "d61aecf1f65f73bb4829bcc24d7b157a53b199a1fae537ccfbd2d87da82daef8"
STOCK = "311768ba6c29453bf7ecc8bfb9b9f3d6810d65cd9f0992ff1d201566b441a792"
WAKE = "f736d3651185e057340df7567294b4671c0f4b2727e1cb541627a054cc2d135e"
WAKE_V3 = "400322bdec8b72240fbf97b35adb7f59e5a7a5db2be527bd2adefe2f993f8ede"


def validate(stock):
    ensure(len(stock) == SIZE, "Expected a full 128 KiB backup")
    ensure(sha256(stock[:A]).hexdigest() == LOADER, "Unknown bootloader")
    ensure(
        sha256(stock[A:Z]).hexdigest() == STOCK,
        "Expected the tested stock 1.00 application",
    )
    ensure(stock[Z:0x1E000] == b"\xff" * (0x1E000 - Z), "Unexpected staging area")
    for region in (stock[0x1E000:0x1E200], stock[0x1F000:0x1F010]):
        ensure(len(set(region)) > 1, "Missing calibration or unit data")


def build(stock, *, auto_off=False):
    if not __debug__:
        raise RuntimeError("Run Python without -O for the firmware checks")
    validate(stock)
    image, labels, _ = make(stock, auto_off=auto_off)
    ensure(image[:A] == stock[:A] and image[Z:] == stock[Z:], "Protected bytes changed")
    expected = WAKE_V3 if auto_off else WAKE
    ensure(sha256(image[A:Z]).hexdigest() == expected, "Unexpected wake application")
    test(image)
    check(image, labels)
    return image
