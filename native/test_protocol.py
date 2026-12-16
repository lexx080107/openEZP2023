"""Regression tests for the native EZP protocol implementation."""
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from protocol import Chip, OP_CONFIGURE, OP_DETECT, OP_END, OP_ERASE, OP_STATUS, OP_STREAM, Programmer


class FakeTransport:
    rev = 0

    def __init__(self, size):
        self.memory = bytearray([0x00] * size)
        self.commands = []
        self.reply = b""
        self.streaming = False
        self.stream_pos = 0

    def write_command(self, packet):
        packet = bytes(packet)
        self.commands.append(packet)
        op = packet[1]
        self.reply = b""
        if op == OP_DETECT:
            reply = bytearray(64)
            reply[0] = 1
            reply[1:4] = bytes.fromhex("EF4017")
            self.reply = bytes(reply)
        elif op == OP_CONFIGURE:
            self.reply = bytes(64)
        elif op == OP_ERASE:
            self.memory[:] = b"\\xff" * len(self.memory)
        elif op == OP_STATUS:
            # Simulate the stale READY response observed in the field log.
            self.reply = bytes(64)
        elif op == OP_STREAM:
            self.streaming = True
            self.stream_pos = 0
            self.reply = bytes(64)
        elif op == OP_END:
            self.streaming = False
        else:
            raise AssertionError(f"unexpected EZP opcode 0x{op:02X}")

    def read(self, size):
        if self.reply:
            out, self.reply = self.reply[:size], self.reply[size:]
            return out
        if self.streaming:
            end = min(self.stream_pos + size, len(self.memory))
            out = bytes(self.memory[self.stream_pos:end])
            self.stream_pos = end
            return out
        raise AssertionError("unexpected USB read")


class EraseRegressionTests(unittest.TestCase):
    def test_first_ready_is_ignored_and_erase_is_verified(self):
        chip = Chip(
            index=216, type="SPI_FLASH", vendor="WINBOND", model="W25Q64",
            jedec=0xEF4017, size=512, page=256, protocol=0, sub=0,
            timing=10, voltage=0,
        )
        transport = FakeTransport(chip.size)
        programmer = Programmer(transport)
        programmer.poll_interval = 0.001

        programmer.erase(chip, threading.Event())

        ops = [packet[1] for packet in transport.commands]
        self.assertEqual(ops.count(OP_STATUS), 2)
        self.assertIn(OP_DETECT, ops)
        self.assertIn(OP_CONFIGURE, ops)
        self.assertIn(OP_STREAM, ops)
        self.assertEqual(ops[ops.index(OP_CONFIGURE) - 1], OP_END)
        self.assertNotIn(0x0B, ops, "speculative raw-SPI WREN must not be sent")
        self.assertEqual(transport.memory, b"\\xff" * chip.size)


if __name__ == "__main__":
    unittest.main()
