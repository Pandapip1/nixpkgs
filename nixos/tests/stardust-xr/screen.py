import colorsys
import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache, reduce
from itertools import groupby
from pathlib import Path

from PIL import Image

class Bar(Enum):

    YELLOW = 60.0
    CYAN = 180.0
    GREEN = 120.0
    MAGENTA = 300.0
    RED = 0.0
    BLUE = 240.0


COLORBAR_ORDER = (Bar.YELLOW, Bar.CYAN, Bar.GREEN, Bar.MAGENTA, Bar.RED, Bar.BLUE)
COLORBAR_MIN_WIDTH = 48
BAR_MIN_RUN = 3
BAR_MAX_GAP = 4


@dataclass(frozen=True)
class Run:
    bar: Bar
    start: int
    end: int


@dataclass(frozen=True)
class Match:
    row: int
    start: int
    end: int


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    pixels: bytes


def hue_distance(a: float, b: float) -> float:
    distance = abs(a - b) % 360.0
    return min(distance, 360.0 - distance)


@lru_cache(maxsize=None)
def classify(red: int, green: int, blue: int) -> Bar | None:
    hue, saturation, value = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    if saturation < 0.4 or value < 0.25:
        return None
    bar = min(Bar, key=lambda bar: hue_distance(hue * 360.0, bar.value))
    return bar if hue_distance(hue * 360.0, bar.value) <= 25.0 else None


def load(path: Path) -> Frame:
    image = Image.open(path).convert("RGB")
    return Frame(image.size[0], image.size[1], image.tobytes())


def classify_row(frame: Frame, row: int) -> tuple[Bar | None, ...]:
    data = frame.pixels[row * frame.width * 3 : (row + 1) * frame.width * 3]
    return tuple(classify(*data[index : index + 3]) for index in range(0, len(data), 3))


def runs(classes: tuple[Bar | None, ...]) -> tuple[Run, ...]:
    stretches: list[Run] = []
    position = 0
    for bar, group in groupby(classes):
        length = len(list(group))
        if bar is not None and length >= BAR_MIN_RUN:
            stretches.append(Run(bar, position, position + length))
        position += length
    return tuple(
        reduce(
            lambda merged, run: (
                (*merged[:-1], Run(run.bar, merged[-1].start, run.end))
                if merged and merged[-1].bar == run.bar and run.start - merged[-1].end <= BAR_MAX_GAP
                else (*merged, run)
            ),
            stretches,
            (),
        )
    )


def find_sequence(stretches: tuple[Run, ...]) -> tuple[int, int] | None:
    count = len(COLORBAR_ORDER)
    for first in range(len(stretches) - count + 1):
        window = stretches[first : first + count]
        in_order = tuple(run.bar for run in window) == COLORBAR_ORDER
        close = all(right.start - left.end <= BAR_MAX_GAP for left, right in zip(window, window[1:]))
        if in_order and close and window[-1].end - window[0].start >= COLORBAR_MIN_WIDTH:
            return window[0].start, window[-1].end
    return None


def find_colorbar(frame: Frame) -> Match | None:
    for row in range(frame.height):
        span = find_sequence(runs(classify_row(frame, row)))
        if span is not None:
            return Match(row, *span)
    return None


def colorbar_visible(path: Path) -> bool:
    match = find_colorbar(load(path))
    if match is None:
        print(f"colour bars in {path.name}: no row matched")
        return False
    print(f"colour bars in {path.name}: row {match.row}, x {match.start} to {match.end} ({match.end - match.start} px)")
    return True


def share(path: Path, box: tuple[int, int, int, int], matches: Callable[[int, int, int], bool]) -> float:
    data = Image.open(path).convert("RGB").crop(box).tobytes()
    hits = sum(1 for index in range(0, len(data), 3) if matches(*data[index : index + 3]))
    return hits / (len(data) // 3)


def grid_environment_visible(path: Path) -> bool:
    width, height = Image.open(path).size
    sky = share(path, (0, 30, width, 340), lambda r, g, b: max(r, g, b) >= 12 and g >= r + 4 and b >= r + 4)
    grid = share(path, (0, 420, width, height - 30), lambda r, g, b: g >= 50 and g >= r + 25)
    print(f"the_grid in {path.name}: sky {sky:.2%}, floor grid {grid:.2%}")
    return sky >= 0.9 and grid >= 0.05


def center_occupied(path: Path) -> bool:
    image = Image.open(path).convert("RGB")
    width, height = image.size
    data = image.crop((width // 2 - 30, height // 2 - 30, width // 2 + 30, height // 2 + 30)).tobytes()
    lit = sum(1 for index in range(0, len(data), 3) if max(data[index : index + 3]) >= 24)
    share = lit / (len(data) // 3)
    print(f"centre coverage in {path.name}: {share:.2%}")
    return share >= 0.5


VALIDATION_LAYER = "libVkLayer_khronos_validation.so"
WAYLAND_SERVICE = "stardust-xr-wayland-service.service"
VALIDATION_MESSAGE = re.compile(r"Validation (?:Performance Warning|Warning|Error|Information)|VUID-|UNASSIGNED-")


def layer_mappings(maps: str) -> tuple[str, ...]:
    return tuple(line for line in maps.splitlines() if VALIDATION_LAYER in line)


def validation_messages(journal: str) -> tuple[str, ...]:
    return tuple(line for line in journal.splitlines() if VALIDATION_MESSAGE.search(line))


def assert_validation_clean(machine, uid: str) -> None:
    pid = machine.succeed(f"systemctl --user -M alice@.host show -p MainPID --value {WAYLAND_SERVICE}").strip()
    mappings = layer_mappings(machine.succeed(f"cat /proc/{pid}/maps"))
    if not mappings:
        raise Exception(f"{VALIDATION_LAYER} is not loaded in {WAYLAND_SERVICE} (pid {pid})")
    print(f"validation layer loaded in {WAYLAND_SERVICE} (pid {pid}): {mappings[0].split(maxsplit=5)[-1]}")
    machine.sleep(10)
    journal = machine.succeed(f"journalctl --no-pager _UID={uid} _SYSTEMD_USER_UNIT={WAYLAND_SERVICE}")
    messages = validation_messages(journal)
    if messages:
        print(journal)
        raise Exception(f"{len(messages)} Vulkan validation messages from {WAYLAND_SERVICE}, first: {messages[0]}")
    print(f"no Vulkan validation messages from {WAYLAND_SERVICE}")
