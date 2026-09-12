"""Compose the player Blender renders using the shared sheet layout."""

from pathlib import Path

import pygame

import compose_blender_turntable as base


base.INPUT_DIR = Path(__file__).resolve().parent / "blender-output-chibi"
base.OUTPUT_PATH = Path(__file__).resolve().parent / "blender_player_chibi_turntable.png"
base.PERSON_LABEL = "PLAYER"
base.INPUT_PERSON = "player"


def main() -> None:
    pygame.init()
    pygame.display.set_mode((1, 1), flags=pygame.HIDDEN)
    try:
        pygame.image.save(base.generate_sheet(), base.OUTPUT_PATH)
        print(base.OUTPUT_PATH)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
