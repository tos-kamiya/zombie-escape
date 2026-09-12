"""Compose the box-body player and colleague renders into review sheets."""

from __future__ import annotations

from pathlib import Path

import pygame


HERE = Path(__file__).resolve().parent
INPUT = HERE / "blender-output-box"
FRAME_COUNT = 16
COLUMNS = 8
CELL_W = 170
CELL_H = 190
MARGIN = 30
HEADER = 82
BG = (17, 22, 29)
PANEL = (25, 32, 41)
CHECKER = ((43, 57, 70), (50, 64, 79))


def _sheet(person: str, label: str) -> pygame.Surface:
    width = MARGIN * 2 + COLUMNS * CELL_W
    height = HEADER + 38 + CELL_H * 2 + MARGIN
    sheet = pygame.Surface((width, height))
    sheet.fill(BG)
    title = pygame.font.SysFont("DejaVu Sans", 25, bold=True)
    muted = pygame.font.SysFont("DejaVu Sans", 13)
    small = pygame.font.SysFont("DejaVu Sans", 11)
    sheet.blit(title.render(f"BLENDER {label} — BOX-BODY TURNAROUND", True, (220, 227, 235)), (MARGIN, 18))
    sheet.blit(muted.render("Square torso · same proportions and camera · 16 directions · 0° E · 90° S/front", True, (151, 164, 178)), (MARGIN, 53))
    top = HEADER
    pygame.draw.rect(sheet, PANEL, (16, top, width - 32, 38 + CELL_H * 2 - 10), border_radius=8)
    for frame in range(FRAME_COUNT):
        row, column = divmod(frame, COLUMNS)
        x = MARGIN + column * CELL_W
        y = top + 38 + row * CELL_H
        sheet.blit(small.render(f"{frame:02d}  {frame * 360 / FRAME_COUNT:06.2f}°", True, (151, 164, 178)), (x + 8, y + 3))
        rect = pygame.Rect(x + 5, y + 22, 160, 160)
        for cy in range(rect.top, rect.bottom, 10):
            for cx in range(rect.left, rect.right, 10):
                pygame.draw.rect(sheet, CHECKER[((cx - rect.left) // 10 + (cy - rect.top) // 10) % 2], (cx, cy, 10, 10))
        image = pygame.image.load(INPUT / person / f"frame_{frame:02d}.png").convert_alpha()
        sheet.blit(image, rect.topleft)
    return sheet


def main() -> None:
    pygame.init()
    pygame.display.set_mode((1, 1), flags=pygame.HIDDEN)
    try:
        for person, label in (("player", "PLAYER"), ("female", "FEMALE PLAYER"), ("colleague", "COLLEAGUE")):
            pygame.image.save(_sheet(person, label), HERE / f"blender_{person}_box_turntable.png")
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
