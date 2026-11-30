#!/usr/bin/env python3
"""PortaPack Mayhem USB shell helper (no pyserial: termios only).

  pp.py shot OUT.png            screenshot (screenframe)
  pp.py button N [N ...]        1 Right 2 Left 3 Down 4 Up 5 Select 6 DFU, 7/8 encoder
  pp.py touch X Y
  pp.py keys TEXT               type ASCII text (keyboard)
  pp.py app NAME                appstart NAME (pp.py cmd applist lists them)
  pp.py put LOCAL REMOTE        upload a file (REMOTE like /APPS/lora_rx.ppma)
  pp.py get REMOTE              print a (text) file from the SD card
  pp.py flash REMOTE            flash a firmware .bin / .ppfw.tar already on the SD card
  pp.py cmd TEXT                any shell command, prints the reply
"""
import glob, os, select, sys, termios, time, tty

PROMPT = b"ch> "


class Shell:
    def __init__(self, dev=None):
        dev = dev or (sorted(glob.glob("/dev/ttyACM*")) or [None])[0]
        if not dev:
            sys.exit("no /dev/ttyACM* (is the PortaPack on USB, in Mayhem mode?)")
        self.fd = os.open(dev, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self.fd)
        attrs = termios.tcgetattr(self.fd)
        attrs[3] &= ~termios.ECHO
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        self.drain(0.3)

    def write_all(self, data):
        # a tty write can take only part of the buffer
        view = memoryview(data)
        while view:
            select.select([], [self.fd], [], 5)
            n = os.write(self.fd, view)
            view = view[n:]

    def drain(self, t=0.1):
        end = time.time() + t
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.05)
            if r:
                os.read(self.fd, 65536)

    def read_until(self, marks, timeout=10.0):
        buf = b""
        end = time.time() + timeout
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.1)
            if r:
                buf += os.read(self.fd, 65536)
                for m in marks:
                    if m in buf:
                        return buf
        raise TimeoutError(f"timeout, got {buf[-300:]!r}")

    def cmd(self, text, timeout=10.0, marks=(PROMPT,)):
        self.drain(0.05)
        os.write(self.fd, text.encode() + b"\r\n")
        out = self.read_until(marks, timeout)
        lines = out.replace(b"\r", b"").decode(errors="replace").split("\n")
        if lines and lines[0].strip() == text.strip():  # echo
            lines = lines[1:]
        return "\n".join(l for l in lines if l.strip() and not l.startswith("ch>")).strip()

    def screenshot(self, path):
        from PIL import Image
        self.drain(0.05)
        os.write(self.fd, b"screenframe\r\n")
        raw = self.read_until([b"ok\r\n"], 60).replace(b"\r", b"").split(b"\n")
        rows = [l for l in raw if len(l) >= 240 * 6 and all(c in b"0123456789ABCDEF" for c in l[:12])]
        h = len(rows)
        img = Image.new("RGB", (240, h))
        px = img.load()
        for y, l in enumerate(rows):
            for x in range(240):
                px[x, y] = (int(l[6 * x:6 * x + 2], 16), int(l[6 * x + 2:6 * x + 4], 16), int(l[6 * x + 4:6 * x + 6], 16))
        img = img.resize((480, 2 * h), Image.NEAREST)  # easier to read
        img.save(path)
        self.drain(0.2)
        return h

    def get(self, remote):
        size = int(self.cmd(f"filesize {remote}").split()[0])
        self.cmd("fclose")
        if "ok" not in self.cmd(f"fopen {remote}"):
            sys.exit("fopen failed")
        self.cmd("fseek 0")  # fopen opens at the end of the file
        self.drain(0.05)
        os.write(self.fd, f"fread {size}\r\n".encode())
        out = self.read_until([PROMPT], 20).replace(b"\r", b"").decode(errors="replace")
        self.cmd("fclose")
        hexdata = "".join(l.strip() for l in out.split("\n") if l.strip() and all(c in "0123456789ABCDEFabcdef" for c in l.strip()))
        return bytes.fromhex(hexdata)

    def put(self, local, remote, chunk=4096):
        data = open(local, "rb").read()
        self.cmd(f"unlink {remote}")
        r = self.cmd(f"fopen {remote}")
        if "ok" not in r:
            sys.exit(f"fopen failed: {r}")
        for i in range(0, len(data), chunk):
            part = data[i:i + chunk]
            os.write(self.fd, f"fwb {len(part)}\r\n".encode())
            self.read_until([b"send "], 10)
            self.read_until([b"bytes\r\n"], 10)
            self.write_all(part)
            self.read_until([b"ok\r\n"], 30)
            if (i // chunk) % 64 == 63:
                print(f"  {i + len(part)} / {len(data)}", file=sys.stderr, flush=True)
        self.cmd("fclose")
        size = self.cmd(f"filesize {remote}")
        return len(data), size


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    s = Shell(os.environ.get("PP_DEV"))
    op = a[0]
    if op == "shot":
        print("rows", s.screenshot(a[1]), "->", a[1])
    elif op == "button":
        for n in a[1:]:
            s.cmd(f"button {n}")
    elif op == "touch":
        print(s.cmd(f"touch {a[1]} {a[2]}"))
    elif op == "keys":
        print(s.cmd("keyboard " + " ".join(a[1:]).encode().hex().upper()))
    elif op == "app":
        print(s.cmd(f"appstart {a[1]}", timeout=15))
    elif op == "put":
        print("sent %d bytes, device reports: %s" % s.put(a[1], a[2]))
    elif op == "get":
        sys.stdout.write(s.get(a[1]).decode(errors="replace"))
    elif op == "flash":
        print(s.cmd(f"flash {a[1]}", timeout=10, marks=(b"Flashing started", b"error", b"not found")))
    elif op == "cmd":
        print(s.cmd(" ".join(a[1:]), timeout=30))


if __name__ == "__main__":
    main()
