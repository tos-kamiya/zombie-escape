"""Shared BGM controls for the settings and pause menus."""

from __future__ import annotations

from ..colors import LIGHT_GRAY, WHITE
from ..engine import gfx
from ..engine.rect import Rect
from ..font_utils import load_font, render_text_surface
from ..input_utils import CommonAction, InputSnapshot
from ..localization import get_font_settings
from ..localization import translate as tr
from ..models import Stage
from ..music import Music
from ..render.hud import accel_hint_bottom
from ..render_constants import GAMEPLAY_FONT_SIZE, RenderAssets


def draw_speaker(screen: gfx.Surface, x: int, y: int, music: Music) -> None:
    color = LIGHT_GRAY
    gfx.draw.rect(screen, color, (x, y + 4, 3, 5))
    gfx.draw.polygon(
        screen, color, [(x + 2, y + 4), (x + 6, y + 1), (x + 6, y + 11), (x + 2, y + 8)]
    )
    if music.muted:
        gfx.draw.line(screen, color, (x + 1, y + 12), (x + 12, y + 1), 2)
    elif music.volume:
        for i in (8, 11):
            radius = i - 7
            gfx.draw.lines(
                screen,
                color,
                False,
                [(x + i, y + 6 - radius), (x + i + 1, y + 6), (x + i, y + 6 + radius)],
            )


def draw_mute_hint(
    screen: gfx.Surface, music: Music, assets: RenderAssets, stage: Stage
) -> None:
    settings = get_font_settings()
    font = load_font(settings.resource, settings.scaled_size(GAMEPLAY_FONT_SIZE))
    label = render_text_surface(
        font,
        tr("hud.unmute_hint" if music.muted else "hud.mute_hint"),
        LIGHT_GRAY,
        line_height_scale=settings.line_height_scale,
    )
    bottom = accel_hint_bottom(assets, stage) - label.get_height() - 4
    right = assets.screen_width - 12
    if music.muted:
        icon_x = assets.screen_width - 17
        draw_speaker(screen, icon_x, bottom - label.get_height() // 2 - 6, music)
        right = icon_x - 4
    screen.blit(label, label.get_rect(right=right, bottom=bottom))


class VolumeControl:
    def __init__(self, music: Music) -> None:
        self.music = music
        self.buttons: list[Rect] = []

    def adjust(self, direction: int) -> bool:
        old = self.music.volume
        self.music.volume = max(0, min(100, old + direction * 10))
        return old != self.music.volume

    def handle_input(self, snapshot: InputSnapshot) -> bool:
        return self.adjust(
            int(snapshot.pressed(CommonAction.RIGHT))
            - int(snapshot.pressed(CommonAction.LEFT))
        )

    def click(self, pos: tuple[int, int]) -> bool:
        for button, direction in zip(self.buttons, (0, -1, 1)):
            if button.collidepoint(pos):
                if direction:
                    return self.adjust(direction)
                self.music.toggle_mute()
                break
        return False

    def draw(self, screen: gfx.Surface, row: Rect) -> None:
        x, y = row.center
        self.buttons = [Rect(x + dx, row.top, 20, row.height) for dx in (-32, -10, 46)]
        settings = get_font_settings()
        font = load_font(settings.resource, settings.scaled_size(11))
        for label, cx in (("BGM", x - 50), (f"{self.music.volume}%", x + 28)):
            text = render_text_surface(
                font, label, WHITE, line_height_scale=settings.line_height_scale
            )
            screen.blit(text, text.get_rect(center=(cx, y)))
        draw_speaker(screen, x - 28, y - 6, self.music)
        for button, direction in zip(self.buttons[1:], (-1, 1)):
            cx = button.centerx
            gfx.draw.polygon(
                screen,
                WHITE,
                [
                    (cx + direction * 3, y),
                    (cx - direction * 2, y - 3),
                    (cx - direction * 2, y + 3),
                ],
            )
