import pygame
import config


class Screen:
    def __init__(self):
        self.window = pygame.display.set_mode(
            (config.WINDOW_WIDTH, config.WINDOW_HEIGHT)
        )
        pygame.display.set_caption("Porkball")
        self.canvas = pygame.Surface(
            (config.INTERNAL_WIDTH, config.INTERNAL_HEIGHT)
        )

    def start_frame(self):
        self.canvas.fill(config.COLOR_BG)

    def end_frame(self):
        raw = pygame.transform.scale(
            self.canvas,
            (config.WINDOW_WIDTH, config.WINDOW_HEIGHT)
        )
        self.window.blit(raw, (0, 0))
        pygame.display.flip()
