"""Compose the low-cost zombie renders into a review sheet."""

from __future__ import annotations

from pathlib import Path

import pygame


HERE = Path(__file__).resolve().parent
INPUT_DIR = HERE / "blender-output-zombie"
OUTPUT_PATH = HERE / "blender_zombie_turntable.png"
FRAME_COUNT = 16
COLUMNS = 8
CELL = 170
MARGIN = 30
HEADER = 82
BG = (17, 22, 29)
PANEL = (25, 32, 41)
CHECKER = ((43, 57, 70), (50, 64, 79))


def main() -> None:
    pygame.init()
    pygame.display.set_mode((1, 1), flags=pygame.HIDDEN)
    try:
        sheet = pygame.Surface((MARGIN * 2 + COLUMNS * CELL, HEADER + 38 + 190 * 2 + MARGIN))
        sheet.fill(BG)
        title = pygame.font.SysFont("DejaVu Sans", 25, bold=True)
        muted = pygame.font.SysFont("DejaVu Sans", 13)
        sheet.blit(title.render("BLENDER ZOMBIE — LOW-COST TURNAROUND", True, (220, 227, 235)), (MARGIN, 18))
        sheet.blit(muted.render("Coarse icospheres · flat materials · 16 directions · 0° E · 90° S/front", True, (151, 164, 178)), (MARGIN, 53))
        top = HEADER
        pygame.draw.rect(sheet, PANEL, (16, top, sheet.get_width() - 32, 38 + 190 * 2 - 10), border_radius=8)
        for frame in range(FRAME_COUNT):
            row, column = divmod(frame, COLUMNS)
            x = MARGIN + column * CELL
            y = top + 38 + row * 190
            font = pygame.font.SysFont("DejaVu Sans", 11)
            sheet.blit(font.render(f"{frame:02d}  {frame * 360 / FRAME_COUNT:06.2f}°", True, (151, 164, 178)), (x + 8, y + 3))
            rect = pygame.Rect(x + 5, y + 22, 160, 160)
            for cy in range(rect.top, rect.bottom, 10):
                for cx in range(rect.left, rect.right, 10):
                    pygame.draw.rect(sheet, CHECKER[((cx - rect.left) // 10 + (cy - rect.top) // 10) % 2], (cx, cy, 10, 10))
            image = pygame.image.load(INPUT_DIR / f"frame_{frame:02d}.png").convert_alpha()
            sheet.blit(image, rect.topleft)
        pygame.image.save(sheet, OUTPUT_PATH)
        print(OUTPUT_PATH)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
