"""Hardware readings for the dash screens, from /proc and /sys (stdlib only)."""
import glob
import os
import re
import time
from typing import NamedTuple, Optional

from .draw import clamp01

SAMPLE_EVERY = 0.5   # seconds between sensor reads
PCI_RE = re.compile(r"/[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.\d")

# Sensor keys, also the letters drawn under each column.
CPU, NVME, GPU_TEMP, AMBIENT = "C", "N", "G", "A"   # temperatures
IGPU, DGPU = "I", "D"                                # GPU load


class GpuDevice(NamedTuple):
    pci_depth: int     # PCI bridges above the device; the dGPU sits deeper
    device: str        # resolved sysfs device directory
    busy_path: str     # gpu_busy_percent


class BatteryState(NamedTuple):
    capacity: int      # percent, all packs combined
    charging: bool
    plugged: bool


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _read_int(path):
    try:
        return int(_read(path))
    except (TypeError, ValueError):
        return None


def _hottest(paths):
    vals = [v for v in (_read_int(p) for p in paths if p) if v is not None]
    return max(vals) / 1000 if vals else None


class Sensors:
    """Every value is None/empty when unavailable."""

    def __init__(self):
        self.cores, self.cpu_total = [], 0.0
        self.ram, self.swap = 0.0, None
        self.temps = {}                  # key -> degrees C or None
        self.gpu = {IGPU: None, DGPU: None}
        self.dgpu_awake = False
        self.fans = []
        self.rx = self.tx = 0.0          # bytes/s
        self.bat: Optional[BatteryState] = None
        self._stat = self._net = None
        self._discover()
        self.sample(dgpu=False)

    # -- questions the dashboard asks
    # Each returns True/False, or None when the alert is on but the reading is
    # unavailable, so the caller can hold an active alert through a failed read.
    def cpu_hot(self, limit):
        if not limit:
            return False
        t = self.temps.get(CPU)
        return None if t is None else t >= limit

    def battery_low(self, limit):
        if not limit:
            return False
        if self.bat is None:
            return None
        return not self.bat.plugged and self.bat.capacity <= limit

    @property
    def has_igpu(self):
        return self.igpu is not None

    @property
    def has_dgpu(self):
        return self.dgpu is not None

    # -- discovery
    def _discover(self):
        gpus, boot_vga = [], {}
        for card in glob.glob("/sys/class/drm/card*"):
            busy = card + "/device/gpu_busy_percent"
            if re.fullmatch(r"card\d+", os.path.basename(card)) and os.path.exists(busy):
                dev = os.path.realpath(card + "/device")
                gpus.append(GpuDevice(len(PCI_RE.findall(dev)), dev, busy))
                boot_vga[dev] = _read(card + "/device/boot_vga")
        gpus.sort()
        self.igpu = self.dgpu = None
        # On laptops the integrated GPU drives the boot display (boot_vga=1) and
        # the discrete one does not. Without boot_vga, the dGPU sits behind more
        # PCI bridges.
        integrated = [g for g in gpus if boot_vga[g.device] == "1"]
        if len(gpus) == 1:
            if boot_vga[gpus[0].device] == "0":
                self.dgpu = gpus[0]          # sole GPU, but a discrete one
            else:
                self.igpu = gpus[0]
        elif gpus:
            self.igpu = integrated[0] if integrated else gpus[0]
            self.dgpu = next(g for g in reversed(gpus) if g != self.igpu)

        cpu, ec_cpu, nvme, ambient, igpu_temps, dgpu_temps = [], [], [], [], [], []
        ec_fans, other_fans = [], []
        for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
            name = _read(h + "/name")
            dev = os.path.realpath(h + "/device") if os.path.exists(h + "/device") else ""
            temps = {}
            for p in sorted(glob.glob(h + "/temp*_input")):
                temps[_read(p[:-6] + "_label") or os.path.basename(p)] = p
            first = next(iter(temps.values()), None)
            if name == "k10temp":
                cpu.append(temps.get("Tctl", first))
            elif name == "coretemp":
                cpu.append(temps.get("Package id 0", first))
            elif name == "nvme":
                nvme.append(temps.get("Composite", first))
            elif name == "cros_ec":
                ambient += [p for label, p in temps.items() if label.startswith("ambient")][:1]
                ec_cpu += [p for label, p in temps.items() if label.startswith("cpu")][:1]
                ec_fans += sorted(glob.glob(h + "/fan*_input"))
            elif name == "amdgpu":
                p = temps.get("junction", temps.get("edge", first))
                if self.dgpu and dev == self.dgpu.device:
                    dgpu_temps.append(p)
                elif self.igpu and dev == self.igpu.device:
                    igpu_temps.append(p)
            else:
                other_fans += sorted(glob.glob(h + "/fan*_input"))
        self.temp_paths = {CPU: cpu or ec_cpu, NVME: nvme, AMBIENT: ambient}
        # G is the dGPU when there is one (read only while it is awake), else the iGPU
        self.gpu_temp_paths = dgpu_temps if self.dgpu else igpu_temps
        self.fan_paths = ec_fans or other_fans

        self.bat_paths, self.mains = [], []
        for ps in sorted(glob.glob("/sys/class/power_supply/*")):
            kind = _read(ps + "/type")
            # scope=Device marks peripherals (mice, headsets), not system batteries
            if kind == "Battery" and _read(ps + "/present") != "0" and _read(ps + "/scope") != "Device":
                self.bat_paths.append(ps)
            elif kind == "Mains":
                self.mains.append(ps)

    # -- sampling
    def sample(self, dgpu):
        """Refresh every reading. `dgpu`: allowed to read the dGPU (if it is awake)."""
        self._sample_cpu()
        self._sample_memory()

        # Never wake a runtime-suspended dGPU: only read it when it is known to be up.
        # "unsupported" = runtime PM disabled, so the device is always powered.
        # An unreadable status is not proof it is awake.
        self.dgpu_awake = self.has_dgpu and \
            _read(self.dgpu.device + "/power/runtime_status") in ("active", "unsupported")
        read_dgpu = dgpu and self.dgpu_awake

        self.temps = {k: _hottest(v) for k, v in self.temp_paths.items()}
        self.temps[GPU_TEMP] = _hottest(self.gpu_temp_paths) if (read_dgpu or not self.has_dgpu) else None
        self.gpu[IGPU] = _read_int(self.igpu.busy_path) if self.igpu else None
        self.gpu[DGPU] = _read_int(self.dgpu.busy_path) if read_dgpu else None

        self.fans = [_read_int(p) for p in self.fan_paths]  # None = unreadable, keeps positions
        self._sample_net()
        self._sample_battery()

    def _sample_cpu(self):
        """Busy fraction per thread from /proc/stat deltas."""
        stat = {}
        try:
            with open("/proc/stat") as f:
                for line in f:
                    if line.startswith("cpu"):
                        p = line.split()
                        vals = [int(v) for v in p[1:9]]
                        stat[p[0]] = (sum(vals), vals[3] + vals[4])
        except (OSError, ValueError, IndexError):
            return  # keep the last readings and the old baseline
        if "cpu" not in stat:
            return
        if self._stat:
            def busy(k):
                t0, i0 = self._stat.get(k, stat[k])
                t1, i1 = stat[k]
                return clamp01(1 - (i1 - i0) / (t1 - t0)) if t1 > t0 else 0.0
            self.cpu_total = busy("cpu")
            self.cores = [busy(k) for k in sorted((k for k in stat if k != "cpu"),
                                                   key=lambda k: int(k[3:]))]
        self._stat = stat

    def _sample_memory(self):
        mem = {}
        try:
            with open("/proc/meminfo") as f:
                for line in f:
                    k, v = line.split(":", 1)
                    mem[k] = int(v.split()[0])
        except (OSError, ValueError, IndexError):
            return
        if mem.get("MemTotal"):
            self.ram = 1 - mem.get("MemAvailable", 0) / mem["MemTotal"]
            swap_total = mem.get("SwapTotal", 0)
            self.swap = (1 - mem.get("SwapFree", 0) / swap_total) if swap_total else None

    def _sample_net(self):
        rx = tx = 0
        try:
            with open("/proc/net/dev") as f:
                for line in f.readlines()[2:]:
                    name, data = line.rsplit(":", 1)  # names may contain ':'
                    if os.path.exists(f"/sys/class/net/{name.strip()}/device"):  # physical NICs only
                        d = data.split()
                        rx += int(d[0])
                        tx += int(d[8])
        except (OSError, ValueError, IndexError):
            return  # keep the old baseline (and its time) so the next good read isn't a burst
        now = time.monotonic()
        if self._net and now > self._net[2]:
            # measured against the baseline's own timestamp, so failed reads,
            # slow frames or a stalled loop never inflate the rate
            elapsed = now - self._net[2]
            self.rx = max(0, rx - self._net[0]) / elapsed
            self.tx = max(0, tx - self._net[1]) / elapsed
        self._net = (rx, tx, now)

    @staticmethod
    def _pack_counters(b):
        """(unit, now, full) for one pack, or None if it reports neither metric."""
        for unit in ("energy", "charge"):
            n, f = _read_int(f"{b}/{unit}_now"), _read_int(f"{b}/{unit}_full")
            if n is not None and f:
                return unit, n, f
        return None

    def _sample_battery(self):
        """Combine every pack: weighted by size when all packs report the same
        metric (energy or charge), otherwise a plain average of their capacities."""
        if not self.bat_paths:
            return
        caps, counters, statuses = [], [], []
        for b in self.bat_paths:
            cap = _read_int(b + "/capacity")
            if cap is None:
                continue
            caps.append(cap)
            statuses.append(_read(b + "/status") or "")
            counters.append(self._pack_counters(b))
        if not caps:
            self.bat = None
            return
        comparable = len(caps) > 1 and all(counters) and len({c[0] for c in counters}) == 1
        if comparable:
            cap = round(100 * sum(c[1] for c in counters) / sum(c[2] for c in counters))
        else:
            cap = round(sum(caps) / len(caps))
        plugged = any(s in ("Charging", "Full", "Not charging") for s in statuses) or \
            any(_read(m + "/online") == "1" for m in self.mains)
        self.bat = BatteryState(min(100, cap), "Charging" in statuses, plugged)
