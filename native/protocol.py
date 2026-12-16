"""Faithful Python port of the openEZP2023 EZP2023+ protocol core."""
from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path
import struct
import threading
import sys
import time
import logging

VID, PID = 0x1FC8, 0x310B
PACKET_SIZE = 64
REV_A, REV_B = 0, 1
PROTOCOLS = {"spi-flash": 0, "24xx": 1, "93xx": 2, "25xx": 3, "95xx": 4}
VOLTAGES = {"3.3V": 0, "1.8V": 1, "5V": 2}
CLOCKS = ["12 MHz", "6 MHz", "3 MHz", "1.5 MHz", "750 kHz", "375 kHz"]
ENDPOINTS = {REV_A: (0x02, 0x01, 0x82), REV_B: (0x04, 0x05, 0x85)}
DETECT_SIGNATURE = 0x9A7336BD
OP_ERASE, OP_STREAM, OP_CONFIGURE, OP_END, OP_DETECT, OP_STATUS, OP_SPI = 2, 5, 7, 8, 9, 10, 11
ERASE_CHIP_ARG = 0x8000

@dataclass
class Chip:
    index: int
    type: str
    vendor: str
    model: str
    jedec: int
    size: int
    page: int
    protocol: int
    sub: int
    timing: int
    voltage: int
    extend: int = 0
    eeprom: int = 0
    eeprom_page: int = 0

    @property
    def needs_18v(self):
        m = self.model.upper()
        prefixes = ("MX25U","MX25R","MX66U","GD25LQ","GD25LB","GD25LE","SST25WF","SST26WF","ZB25LQ","FM25M","EN25S","IS25W","AT25SL","MT25QU","XM25QU")
        if self.voltage == 1 or "1.8V" in m or m.startswith(prefixes):
            return True
        if m.startswith("W25Q"):
            rest = m[4:].lstrip("0123456789")
            if len(rest) >= 3 and rest[0].isalpha() and rest[1] in "BDEFJ" and rest[2] == "W":
                return True
            if len(rest) >= 2 and rest[0] in "BDEFJ" and rest[1] == "W":
                return True
        if m.startswith("BY25Q"):
            rest = m[5:].lstrip("0123456789")
            return rest.startswith(tuple("ABCDEFGHIJKMNOPQRSTUVWXYZ")) and "L" in rest
        return False

    @property
    def protocol_name(self):
        return ("SPI flash", "24xx I2C EEPROM", "93xx Microwire EEPROM", "25xx SPI EEPROM", "95xx SPI EEPROM")[self.protocol] if 0 <= self.protocol <= 4 else f"Protocol {self.protocol}"

def load_chips():
    module_dir = Path(__file__).resolve().parent
    candidates = []
    # PyInstaller one-folder builds place bundled data beside the frozen modules.
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        candidates.append(Path(frozen) / "ezp" / "chips.json")
    candidates.extend((
        module_dir / "ezp" / "chips.json",
        Path(sys.executable).resolve().parent / "_internal" / "ezp" / "chips.json",
        module_dir.parent / "ezp" / "chips.json",
    ))
    path = next((candidate for candidate in candidates if candidate.is_file()), None)
    if path is None:
        searched = "\\n".join(str(candidate) for candidate in candidates)
        raise FileNotFoundError(
            "Не найдена база микросхем ezp/chips.json. Проверены пути:\\n" + searched
        )
    with path.open("r", encoding="utf-8") as f:
        rows = json.load(f)
    chips = []
    for x in rows:
        chips.append(Chip(x["index"], x["type"], x["vendor"], x["model"],
            int(x.get("jedec") or "0", 16), x["size"], x["page"],
            PROTOCOLS[x["protocol"]], x["sub"], x["timing"], VOLTAGES[x["voltage"]],
            x.get("extend",0), x.get("eeprom",0), x.get("eepromPage",0)))
    return chips

def _order(rev):
    return "<" if rev == REV_B else ">"

def packet(rev, flag=0, op=0):
    p = bytearray(PACKET_SIZE)
    p[0], p[1] = flag, op
    return p

def put16(p, rev, off, value): struct.pack_into(_order(rev)+"H", p, off, value & 0xFFFF)
def put32(p, rev, off, value): struct.pack_into(_order(rev)+"I", p, off, value & 0xFFFFFFFF)

def chip_params(p, rev, c):
    p[2], p[3] = c.protocol, c.sub
    put16(p,rev,4,c.page); put16(p,rev,6,c.timing); put32(p,rev,8,c.size)
    put32(p,rev,12,c.jedec); p[0x1C] = c.voltage

def configure_packet(rev,c,clock):
    p=packet(rev,0,OP_CONFIGURE); chip_params(p,rev,c)
    if c.protocol == 0: p[0x10]=clock
    elif c.protocol == 3: p[0x10]=((clock<<4)+c.voltage)&255
    else: p[0x10]=c.voltage
    return p

def detect_packet(rev,c,clock):
    p=packet(rev,0,OP_DETECT); chip_params(p,rev,c); p[0x10]=clock; return p

def stream_packet(rev,addr=0):
    p=packet(rev,0,OP_STREAM); put32(p,rev,8,addr); return p

def erase_packet(rev,arg):
    p=packet(rev,1,OP_ERASE); put16(p,rev,0x1A,arg); return p

def status_packet(): return packet(REV_A,0,OP_STATUS)
def end_packet(): return packet(REV_A,1,OP_END)
def spi_packet(data):
    if len(data)>60: raise ValueError("SPI transfer too long")
    p=packet(REV_A,0,OP_SPI); p[2]=3; p[3]=len(data); p[4:4+len(data)]=data; return p

class Programmer:
    def __init__(self, transport, clock=0, read_chunk=0, progress=None):
        self.t=transport; self.clock=clock; self.read_chunk=read_chunk; self.progress=progress
        # EZP2019 waits 50 ms before issuing each status request; command()
        # adds the matching 50 ms USB reply turnaround before reading it.
        self.poll_interval=0.05

    def _progress(self,done,total):
        if self.progress: self.progress(done,total)

    def _read_full(self,n,cancel):
        out=bytearray()
        while len(out)<n:
            if cancel.is_set(): raise InterruptedError("Operation cancelled")
            part=self.t.read(n-len(out))
            if not part: raise IOError("Empty USB read")
            out.extend(part)
        return bytes(out)

    def command(self,p,reply=False,cancel=None):
        cancel=cancel or threading.Event()
        if cancel.is_set(): raise InterruptedError("Operation cancelled")
        self.t.write_command(p)
        if not reply:
            return None
        # EZP2019-compatible USB turnaround: the EZP firmware needs time
        # to prepare the IN response after each reply-bearing command.
        # Use a cancellable wait so long operations remain interruptible.
        if cancel.wait(0.05):
            raise InterruptedError("Operation cancelled")
        return self._read_full(PACKET_SIZE,cancel)

    def _end(self):
        try: self.t.write_command(end_packet())
        except Exception: pass

    def _session(self,c,fn,cancel):
        self.command(configure_packet(self.t.rev,c,self.clock),True,cancel)
        try: return fn()
        finally: self._end()

    def detect(self,c=None,cancel=None):
        if c is None:
            c=Chip(-1,"SPI_FLASH","Generic","SPI",0,0,256,0,0,0,0)
        logging.info("Detect: sending command; revision=%s clock=%s chip=%s", self.t.rev, self.clock, c.model)
        r=self.command(detect_packet(self.t.rev,c,self.clock),True,cancel)
        logging.info("Detect: received %d-byte reply", len(r))
        self._end()
        logging.info("Detect: end-session sent")
        sig=int.from_bytes(r[60:64],"big")
        bus=r[0]; jedec=int.from_bytes(r[1:4],"big") if bus==1 else 0
        return {"bus":bus,"jedec":jedec,"signature":sig,"signature_ok":sig==DETECT_SIGNATURE,"raw":r}

    def _check(self,c,cancel):
        if c.protocol < 3:
            d=self.detect(c,cancel)
            if d["bus"] == 0: raise RuntimeError("Чип не обнаружен. Проверьте установку и ориентацию.")
        return True

    def _read_stream(self,c,consume,cancel):
        if c.protocol==0 and c.size>0x1000000:
            self.command(spi_packet(b"\xB7"),True,cancel)
        self.command(stream_packet(self.t.rev),True,cancel)
        chunk=self.read_chunk or max(64,c.page)
        for off in range(0,c.size,chunk):
            n=min(chunk,c.size-off)
            data=self._read_full(n,cancel); consume(off,data); self._progress(off+n,c.size)

    def read(self,c,cancel):
        self._check(c,cancel); result=bytearray()
        self._session(c,lambda:self._read_stream(c,lambda _o,b:result.extend(b),cancel),cancel)
        return bytes(result)

    def _compare(self,c,limit,check,cancel):
        self._check(c,cancel); mismatch=[-1]
        def consume(off,b):
            if off>=limit:return
            idx=check(off,b[:min(len(b),limit-off)])
            if idx>=0: mismatch[0]=off+idx; raise StopIteration
        try:
            self._session(c,lambda:self._read_stream(c,consume,cancel),cancel)
        except StopIteration: pass
        return mismatch[0]

    def blank_check(self,c,cancel):
        def chk(_off,b):
            for i,v in enumerate(b):
                if v!=255:return i
            return -1
        return self._compare(c,c.size,chk,cancel)

    def verify(self,c,data,cancel):
        if len(data)>c.size: raise ValueError("Файл больше объёма микросхемы")
        def chk(off,b):
            for i,v in enumerate(b):
                if v!=data[off+i]:return i
            return -1
        return self._compare(c,len(data),chk,cancel)

    def erase(self,c,cancel):
        logging.info("Erase: requested chip=%s protocol=%s size=%s timing=%s revision=%s",
                     c.model, c.protocol, c.size, c.timing, self.t.rev)
        self._check(c,cancel)
        logging.info("Erase: presence check passed for %s", c.model)
        if c.protocol==0:
            # Match the independent EZP2019 implementation: reset the
            # programmer before configuring the chip for an erase operation.
            # The preceding Detect ends its own session, but the explicit
            # reset + settling delay is also performed by the reference code.
            logging.info("Erase: reset command before SPI setup")
            self.command(end_packet(),False,cancel)
            if cancel.wait(0.1):
                raise InterruptedError("Operation cancelled")
            logging.info("Erase: reset settling delay complete")
        def run():
            if c.protocol==0:
                # The EZP firmware performs the SPI chip-erase sequence.
                # Raw 06h/05h passthrough is not part of the confirmed EZP
                # erase protocol; do not send speculative WREN/RDSR packets.
                pkt=erase_packet(self.t.rev,ERASE_CHIP_ARG)
                logging.info("Erase: SPI chip-erase packet=%s", bytes(pkt).hex())
                self.command(pkt,False,cancel)
                logging.info("Erase: chip-erase command sent; polling status every %.3fs", self.poll_interval)
                for i in range(c.timing+1):
                    if cancel.wait(self.poll_interval): raise InterruptedError("Operation cancelled")
                    r=self.command(status_packet(),True,cancel)
                    busy=bool(r[0]&1)
                    logging.info("Erase: status poll=%d reply[0:8]=%s status_byte0=0x%02X busy=%s",
                                 i, r[:8].hex(), r[0], busy)
                    # The independent implementation deliberately ignores a
                    # READY result on the first poll. It may be a stale reply
                    # left over from chip detection / setup rather than the
                    # erase operation's completion status.
                    if not busy and i == 0:
                        logging.info("Erase: ignoring READY on first poll; requiring another status reply")
                        continue
                    if not busy:
                        logging.info("Erase: READY confirmed after %d polls; verifying entire chip is blank", i+1)
                        def verify_erased(off, data):
                            for j, value in enumerate(data):
                                if value != 0xFF:
                                    raise RuntimeError(
                                        f"Стирание не подтверждено: по адресу 0x{off + j:06X} найдено 0x{value:02X}, ожидалось 0xFF"
                                    )
                        self._read_stream(c, verify_erased, cancel)
                        logging.info("Erase: blank verification passed; all %d bytes are 0xFF", c.size)
                        self._progress(c.timing,c.timing); return
                    self._progress(i,c.timing)
                logging.error("Erase: status remained BUSY for %d polls", c.timing+1)
                raise TimeoutError("Не завершилось стирание до истечения тайм-аута")
            if c.protocol==2:
                pkt=erase_packet(self.t.rev,c.timing)
                logging.info("Erase: Microwire packet=%s", bytes(pkt).hex())
                self.command(pkt,False,cancel); return
            page=max(1,c.page)
            logging.info("Erase: page mode page=%d size=%d", page, c.size)
            for addr in range(0,c.size,page):
                if cancel.is_set(): raise InterruptedError("Operation cancelled")
                pkt=erase_packet(self.t.rev,addr)
                if addr==0 or addr+page>=c.size:
                    logging.info("Erase: page command address=0x%X packet=%s", addr, bytes(pkt).hex())
                self.command(pkt,False,cancel)
                self._progress(min(addr+page,c.size),c.size)
        return self._session(c,run,cancel)

    def write(self,c,data,cancel):
        if len(data)>c.size: raise ValueError("Файл больше объёма микросхемы")
        self._check(c,cancel)
        n=len(data)
        while n>0 and data[n-1]==255:n-=1
        if c.page and n%c.page:n=(n//c.page+1)*c.page
        n=min(n,c.size); buf=data[:n].ljust(n,b"\xff")
        chunk=max(64,c.page)
        def run():
            if c.protocol==0 and c.size>0x1000000:self.command(spi_packet(b"\xB7"),True,cancel)
            self.command(stream_packet(self.t.rev),False,cancel)
            for off in range(0,n,chunk):
                if cancel.is_set():raise InterruptedError("Operation cancelled")
                block=buf[off:off+chunk].ljust(chunk,b"\xff")
                self.t.write_data(block);self._progress(min(off+chunk,n),n)
            if c.protocol==1 and cancel.wait(0.1):raise InterruptedError("Operation cancelled")
        return self._session(c,run,cancel)
