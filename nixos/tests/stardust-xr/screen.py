import colorsys
from collections.abc import Callable
from pathlib import Path

from PIL import Image

# wayland-colorbar draws white, yellow, cyan, green, magenta, red, blue and black bars from left to right.
COLORBAR_HUES = [
    ("yellow", 60.0),
    ("cyan", 180.0),
    ("green", 120.0),
    ("magenta", 300.0),
    ("red", 0.0),
    ("blue", 240.0),
]


def hue_distance(a: float, b: float) -> float:
    distance = abs(a - b) % 360.0
    return min(distance, 360.0 - distance)


def colorbar_centers(path: Path) -> dict[str, int]:
    """Return the densest pixel column of each bar colour covering at least 300 pixels."""
    image = Image.open(path).convert("RGB")
    width = image.size[0]
    data = image.tobytes()
    columns = {name: [0] * width for name, _ in COLORBAR_HUES}
    for index in range(len(data) // 3):
        red, green, blue = data[index * 3 : index * 3 + 3]
        hue, saturation, value = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
        if saturation < 0.4 or value < 0.25:
            continue
        name, target = min(COLORBAR_HUES, key=lambda bar: hue_distance(hue * 360.0, bar[1]))
        if hue_distance(hue * 360.0, target) <= 25.0:
            columns[name][index % width] += 1
    return {
        name: max(range(width), key=counts.__getitem__)
        for name, counts in columns.items()
        if sum(counts) >= 300
    }


def colorbar_visible(path: Path) -> bool:
    centers = colorbar_centers(path)
    print(f"colour bar centres in {path.name}: {centers}")
    if len(centers) != len(COLORBAR_HUES):
        return False
    ordered = [centers[name] for name, _ in COLORBAR_HUES]
    return all(left < right for left, right in zip(ordered, ordered[1:]))


def share(path: Path, box: tuple[int, int, int, int], matches: Callable[[int, int, int], bool]) -> float:
    data = Image.open(path).convert("RGB").crop(box).tobytes()
    hits = sum(1 for index in range(0, len(data), 3) if matches(*data[index : index + 3]))
    return hits / (len(data) // 3)


def grid_environment_visible(path: Path) -> bool:
    """Return whether the_grid's teal sky and its floor grid lines are both drawn."""
    width, height = Image.open(path).size
    # The camera looks at the horizon: sky above, floor grid below. Skip the window borders.
    sky = share(path, (0, 30, width, 340), lambda r, g, b: max(r, g, b) >= 12 and g >= r + 4 and b >= r + 4)
    grid = share(path, (0, 420, width, height - 30), lambda r, g, b: g >= 50 and g >= r + 25)
    print(f"the_grid in {path.name}: sky {sky:.2%}, floor grid {grid:.2%}")
    return sky >= 0.9 and grid >= 0.05


def center_occupied(path: Path) -> bool:
    """Return whether something is drawn over most of the centre of the server's 3D view."""
    image = Image.open(path).convert("RGB")
    width, height = image.size
    data = image.crop((width // 2 - 30, height // 2 - 30, width // 2 + 30, height // 2 + 30)).tobytes()
    lit = sum(1 for index in range(0, len(data), 3) if max(data[index : index + 3]) >= 24)
    share = lit / (len(data) // 3)
    print(f"centre coverage in {path.name}: {share:.2%}")
    return share >= 0.5
