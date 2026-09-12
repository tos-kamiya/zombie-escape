"""Compose Blender's transparent directional renders into one review sheet."""

from __future__ import annotations

from pathlib import Path

import pygame


HERE = Path(__file__).resolve().parent
INPUT_DIR = HERE / "blender-output-colleague"
OUTPUT_PATH = HERE / "blender_colleague_turntable.png"
PERSON_LABEL = "COLLEAGUE"
INPUT_PERSON = "colleague"
FRAME_COUNT = 32
COLUMNS = 8
CELL_SIZE = (170, 190)
MARGIN = 30
HEADER = 92
SECTION_HEADER = 38
BACKGROUND = (17, 22, 29)
PANEL = (25, 32, 41)
CHECKER = ((43, 57, 70), (50, 64, 79))
TEXT = (220, 227, 235)
MUTED = (151, 164, 178)


def _font(size: int, *, bold: bool = False) -> pygame.font.Font:
    return pygame.font.SysFont("DejaVu Sans", size, bold=bold)


def _text(
    target: pygame.Surface,
    value: str,
    pos: tuple[int, int],
    *,
    size: int = 14,
    color: tuple[int, int, int] = TEXT,
    bold: bool = False,
) -> None:
    target.blit(_font(size, bold=bold).render(value, True, color), pos)


def _checker(target: pygame.Surface, rect: pygame.Rect) -> None:
    tile = 10
    for y in range(rect.top, rect.bottom, tile):
        for x in range(rect.left, rect.right, tile):
            index = ((x - rect.left) // tile + (y - rect.top) // tile) % 2
            pygame.draw.rect(target, CHECKER[index], (x, y, tile, tile))


def generate_sheet() -> pygame.Surface:
    rows = FRAME_COUNT // COLUMNS
    section_height = SECTION_HEADER + rows * CELL_SIZE[1]
    width = MARGIN * 2 + COLUMNS * CELL_SIZE[0]
    height = HEADER + section_height + MARGIN
    sheet = pygame.Surface((width, height))
    sheet.fill(BACKGROUND)
    _text(sheet, f"BLENDER {PERSON_LABEL} — 3-HEAD ANIME TURNAROUND", (MARGIN, 18), size=25, bold=True)
    _text(
        sheet,
        "Round low-poly forms · high top-down orthographic camera · 32 directions",
        (MARGIN, 52),
        color=MUTED,
    )
    _text(sheet, "0° E · 90° S/front · 180° W · 270° N/back", (MARGIN, 72), size=12, color=MUTED)

    top = HEADER
    pygame.draw.rect(sheet, PANEL, (16, top, width - 32, section_height - 10), border_radius=8)
    _text(sheet, PERSON_LABEL, (MARGIN, top + 9), size=19, bold=True)
    for frame in range(FRAME_COUNT):
        row, column = divmod(frame, COLUMNS)
        cell_x = MARGIN + column * CELL_SIZE[0]
        cell_y = top + SECTION_HEADER + row * CELL_SIZE[1]
        frame_path = INPUT_DIR / INPUT_PERSON / f"frame_{frame:02d}.png"
        image = pygame.image.load(frame_path).convert_alpha()
        backdrop = pygame.Rect(cell_x + 5, cell_y + 22, 160, 160)
        _checker(sheet, backdrop)
        sheet.blit(image, backdrop.topleft)
        degrees = frame * 360 / FRAME_COUNT
        label = f"{frame:02d}  {degrees:06.2f}°"
        if frame in (0, 8, 16, 24):
            label += ("  E", "  S/front", "  W", "  N/back")[frame // 8]
        _text(sheet, label, (cell_x + 8, cell_y + 3), size=11, color=MUTED)
    return sheet


def main() -> None:
    pygame.init()
    pygame.display.set_mode((1, 1), flags=pygame.HIDDEN)
    try:
        pygame.image.save(generate_sheet(), OUTPUT_PATH)
        print(OUTPUT_PATH)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
