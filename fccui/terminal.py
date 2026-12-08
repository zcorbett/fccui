"""A real terminal in the browser, connected to lxplus (or to this computer).

How it works: we start `ssh -tt lxplus` attached to a *pseudo-terminal* (pty),
which is what a terminal window gives a program so it can do colours, cursor
movement, `vim`, `root`, Tab completion and so on. Bytes the program prints
go to the xterm.js widget in the page; keys you type go back into the pty.

Because it reuses the shared login from the Connect tab, it opens instantly
without asking for your password.
"""
from __future__ import annotations

import asyncio
import fcntl
import os
import signal
import struct
import subprocess
import termios

from nicegui import ui

from fccui.remote import CONTROL_PATH, Remote


class PtySession:
    def __init__(self, term: ui.xterm, argv: list[str]):
        self.term = term
        self.argv = argv
        self.proc: subprocess.Popen | None = None
        self.fd: int | None = None

    def start(self, rows: int = 30, cols: int = 120) -> None:
        master, slave = os.openpty()
        self._set_size(master, rows, cols)
        env = dict(os.environ, TERM="xterm-256color")
        self.proc = subprocess.Popen(
            self.argv, stdin=slave, stdout=slave, stderr=slave,
            start_new_session=True, env=env, close_fds=True,
        )
        os.close(slave)
        self.fd = master
        asyncio.get_running_loop().add_reader(master, self._on_output)

    def _on_output(self) -> None:
        try:
            data = os.read(self.fd, 65536)
        except OSError:
            data = b""
        if not data:
            self._finish()
            return
        self.term.write(data)

    def _finish(self) -> None:
        if self.fd is not None:
            asyncio.get_running_loop().remove_reader(self.fd)
            os.close(self.fd)
            self.fd = None
            self.term.writeln("\r\n\x1b[36m[session closed — press Reconnect]\x1b[0m")

    def send(self, data: str) -> None:
        if self.fd is not None:
            os.write(self.fd, data.encode())

    def resize(self, rows: int, cols: int) -> None:
        if self.fd is not None:
            self._set_size(self.fd, rows, cols)

    @staticmethod
    def _set_size(fd: int, rows: int, cols: int) -> None:
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGHUP)
            except ProcessLookupError:
                pass
        if self.fd is not None:
            self._finish()


def lxplus_argv(remote: Remote) -> list[str]:
    return ["ssh", "-tt", "-o", f"ControlPath={CONTROL_PATH}", "-o", "ControlMaster=no",
            "-o", "BatchMode=yes", remote.settings.target]


def local_argv() -> list[str]:
    return [os.environ.get("SHELL", "/bin/bash"), "-l"]
