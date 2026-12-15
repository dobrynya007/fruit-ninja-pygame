from collections import deque
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random
import sys
from typing import NamedTuple

import pygame

WIDTH, HEIGHT, FPS = 800, 500, 60
GRAVITY = 960.0
SLICE_MIN_SPEED = 5.0
MAX_LIVES = 3
COMBO_WINDOW = 0.16
HIGHSCORE_FILE = Path(__file__).with_name("highscore.json")

WHITE = (255, 255, 255)
BLACK = (18, 18, 18)
GOLD = (255, 215, 0)
RED = (225, 55, 55)
BLADE_GLOW = (110, 220, 255)
BLADE_CORE = (245, 252, 255)


class FruitSpec(NamedTuple):
    outer: tuple[int, int, int]
    pith: tuple[int, int, int]
    inner: tuple[int, int, int]
    seed: tuple[int, int, int]
    radius: int
    weight: int


FRUITS = {
    "melon": FruitSpec((36, 140, 48), (225, 240, 200), (235, 60, 75), (35, 25, 25), 34, 22),
    "orange": FruitSpec((250, 140, 0), (255, 230, 175), (255, 180, 40), (255, 245, 210), 28, 22),
    "pomegranate": FruitSpec((180, 28, 52), (235, 195, 170), (215, 35, 65), (120, 10, 30), 29, 22),
    "guava": FruitSpec((125, 205, 65), (230, 245, 195), (245, 130, 145), (235, 220, 140), 26, 22),
    "bomb": FruitSpec((36, 36, 42), (70, 70, 80), (255, 110, 20), (255, 220, 90), 30, 12),
}
FRUIT_KINDS = tuple(FRUITS)
FRUIT_WEIGHTS = tuple(spec.weight for spec in FRUITS.values())


def segment_hits_circle(p1, p2, center, radius):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    len_sq = dx * dx + dy * dy
    if len_sq == 0:
        return (center[0] - p1[0]) ** 2 + (center[1] - p1[1]) ** 2 <= radius * radius

    # проецируем центр на отрезок и зажимаем t, чтобы проверять только участок между p1 и p2
    t = ((center[0] - p1[0]) * dx + (center[1] - p1[1]) * dy) / len_sq
    t = max(0.0, min(1.0, t))
    px = p1[0] + t * dx
    py = p1[1] + t * dy
    return (center[0] - px) ** 2 + (center[1] - py) ** 2 <= radius * radius


def load_highscore():
    if not HIGHSCORE_FILE.exists():
        return 0
    try:
        data = json.loads(HIGHSCORE_FILE.read_text(encoding="utf-8"))
        return max(0, int(data.get("best_score", 0)))
    except (OSError, ValueError, TypeError):
        return 0


def save_highscore(score):
    try:
        HIGHSCORE_FILE.write_text(
            json.dumps({"best_score": score}, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    color: tuple[int, int, int]
    radius: float
    life: float
    max_life: float

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += GRAVITY * 0.65 * dt
        self.life -= dt


class Splat:
    def __init__(self, x, y, color):
        size = 110
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size // 2
        pygame.draw.circle(surf, color, (c, c), random.randint(14, 22))
        for _ in range(random.randint(6, 10)):
            angle = random.uniform(0, math.tau)
            dist = random.uniform(12, 42)
            px = int(c + math.cos(angle) * dist)
            py = int(c + math.sin(angle) * dist)
            pygame.draw.circle(surf, color, (px, py), random.randint(3, 9))

        self.surface = surf
        self.rect = surf.get_rect(center=(int(x), int(y)))
        self.max_life = 2.6
        self.life = self.max_life

    def update(self, dt):
        self.life -= dt

    def draw(self, target, offset):
        alpha = int(150 * max(0.0, self.life / self.max_life))
        self.surface.set_alpha(alpha)
        target.blit(self.surface, self.rect.move(offset))


class Popup:
    def __init__(self, text, x, y, color, font, life=0.9):
        main = font.render(text, True, color)
        shadow = font.render(text, True, BLACK)
        surf = pygame.Surface((main.get_width() + 4, main.get_height() + 4), pygame.SRCALPHA)
        surf.blit(shadow, (2, 2))
        surf.blit(main, (0, 0))

        self.surface = surf
        self.x = max(70.0, min(WIDTH - 70.0, x))
        self.y = y
        self.life = life
        self.max_life = life

    def update(self, dt):
        self.y -= 70.0 * dt
        self.life -= dt

    def draw(self, target):
        alpha = int(255 * max(0.0, self.life / self.max_life))
        self.surface.set_alpha(alpha)
        target.blit(self.surface, self.surface.get_rect(center=(int(self.x), int(self.y))))


class Fruit:
    def __init__(self, kind, x, y, vx, vy, spin, half_side=0):
        self.kind = kind
        self.spec = FRUITS[kind]
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.spin = spin
        self.half_side = half_side
        self.angle = random.uniform(0, 360)
        self.alive = True

    @classmethod
    def spawn(cls, kind):
        spec = FRUITS[kind]
        x = random.uniform(110, WIDTH - 110)
        y = float(HEIGHT + spec.radius + 10)
        vy = -random.uniform(790, 930)
        # считаем vx через время полёта, чтобы траектория оставалась в пределах экрана
        flight_time = (2.0 * abs(vy)) / GRAVITY
        vx = (random.uniform(120, WIDTH - 120) - x) / flight_time
        return cls(kind, x, y, vx, vy, random.uniform(-140, 140))

    @classmethod
    def make_half(cls, parent, side):
        return cls(
            parent.kind,
            parent.x + side * 8,
            parent.y,
            parent.vx + side * random.uniform(100, 170),
            parent.vy - 45,
            side * random.uniform(140, 260),
            half_side=side,
        )

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += GRAVITY * dt
        self.angle = (self.angle + self.spin * dt) % 360

    def is_offscreen(self):
        return self.y > HEIGHT + self.spec.radius + 45 and self.vy > 0


class Assets:
    def __init__(self):
        self.background = self._make_wood_bg()
        self.whole = {}
        self.halves = {}

        for kind, spec in FRUITS.items():
            self.whole[kind] = self._make_whole(kind, spec)
            if kind != "bomb":
                self.halves[(kind, -1)] = self._make_half(spec, -1)
                self.halves[(kind, 1)] = self._make_half(spec, 1)

    def _make_wood_bg(self):
        bg = pygame.Surface((WIDTH, HEIGHT)).convert()
        plank_w = 100
        rng = random.Random(42)  # фиксированный seed, чтобы доски не менялись между запусками
        for i in range(WIDTH // plank_w + 1):
            x = i * plank_w
            base = 62 + (i % 3) * 7
            pygame.draw.rect(bg, (base + 20, base, base - 22), (x, 0, plank_w, HEIGHT))
            for _ in range(10):
                gx = x + rng.randint(6, plank_w - 6)
                tone = base - rng.randint(4, 10)
                pygame.draw.line(bg, (tone + 18, tone, tone - 20), (gx, 0), (gx, HEIGHT), 1)
            pygame.draw.line(bg, (30, 18, 9), (x, 0), (x, HEIGHT), 3)

        pygame.draw.rect(bg, (36, 22, 12), (0, 0, WIDTH, HEIGHT), 10)
        return bg

    def _make_whole(self, kind, spec):
        r = spec.radius
        size = r * 2 + 28
        c = size // 2
        surf = pygame.Surface((size, size), pygame.SRCALPHA)

        if kind == "bomb":
            pygame.draw.circle(surf, spec.outer, (c, c), r)
            pygame.draw.circle(surf, (75, 75, 86), (c - r // 3, c - r // 3), r // 3)
            pygame.draw.line(surf, RED, (c - 7, c - 7), (c + 7, c + 7), 4)
            pygame.draw.line(surf, RED, (c + 7, c - 7), (c - 7, c + 7), 4)
            pygame.draw.rect(surf, (90, 90, 100), (c - 6, c - r - 4, 12, 8), border_radius=2)
            pygame.draw.line(surf, (195, 165, 115), (c, c - r - 3), (c + 10, c - r - 12), 4)
            return surf

        pygame.draw.circle(surf, spec.outer, (c, c), r)
        if kind == "melon":
            for dx in (-14, 0, 14):
                pygame.draw.line(surf, (18, 85, 28), (c + dx, c - r + 7), (c + dx, c + r - 7), 4)
        elif kind == "pomegranate":
            crown = [
                (c - 7, c - r + 3),
                (c - 4, c - r - 7),
                (c, c - r - 2),
                (c + 4, c - r - 7),
                (c + 7, c - r + 3),
            ]
            pygame.draw.polygon(surf, spec.outer, crown)
        elif kind in ("orange", "guava"):
            leaf = [(c, c - r + 2), (c + 12, c - r - 8), (c + 16, c - r + 2)]
            pygame.draw.polygon(surf, (55, 170, 60), leaf)

        pygame.draw.circle(surf, (255, 255, 255, 180), (c - r // 3, c - r // 3), max(4, r // 5))
        return surf

    def _make_half(self, spec, side):
        r = spec.radius
        size = r * 2 + 12
        c = size // 2
        surf = pygame.Surface((size, size), pygame.SRCALPHA)

        pygame.draw.circle(surf, spec.outer, (c, c), r)
        pygame.draw.circle(surf, spec.pith, (c, c), max(4, r - 4))
        pygame.draw.circle(surf, spec.inner, (c, c), max(3, r - 7))
        for i in range(6):
            angle = i * (math.tau / 6) + 0.3
            sx = int(c + math.cos(angle) * (r * 0.45))
            sy = int(c + math.sin(angle) * (r * 0.45))
            pygame.draw.circle(surf, spec.seed, (sx, sy), 2)

        cut = pygame.Rect(c, 0, size - c, size) if side < 0 else pygame.Rect(0, 0, c, size)
        surf.fill((0, 0, 0, 0), cut)
        return surf


class FruitNinja:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Fruit Ninja")
        self.clock = pygame.time.Clock()

        self.fonts = {
            s: pygame.font.SysFont("arial,dejavusans,helvetica", s, bold=True)
            for s in (24, 34, 44, 68)
        }
        self.assets = Assets()
        self.flash_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.overlay.fill((0, 0, 0, 145))

        self.blade = deque(maxlen=14)
        self.prev_mouse = pygame.mouse.get_pos()

        self.fruits = []
        self.particles = []
        self.splats = []
        self.popups = []

        self.score = 0
        self.best_score = load_highscore()
        self.lives = MAX_LIVES
        self.spawn_timer = 0.0
        self.combo_count = 0
        self.combo_timer = 0.0
        self.combo_pos = (WIDTH / 2, HEIGHT / 2)
        self.flash_alpha = 0
        self.shake_timer = 0.0
        self.time = 0.0
        self.state = "menu"

    def _quit(self):
        save_highscore(self.best_score)
        pygame.quit()
        sys.exit()

    def reset(self):
        self.fruits.clear()
        self.particles.clear()
        self.splats.clear()
        self.popups.clear()
        self.blade.clear()
        self.prev_mouse = pygame.mouse.get_pos()

        self.score = 0
        self.lives = MAX_LIVES
        self.spawn_timer = 0.45
        self.combo_count = 0
        self.combo_timer = 0.0
        self.flash_alpha = 0
        self.shake_timer = 0.0
        self.state = "playing"

    def _end_game(self):
        if self.score > self.best_score:
            self.best_score = self.score
            save_highscore(self.best_score)
        self.state = "gameover"

    def _spawn_wave(self):
        count = random.randint(1, min(4, 2 + self.score // 15))
        for kind in random.choices(FRUIT_KINDS, weights=FRUIT_WEIGHTS, k=count):
            self.fruits.append(Fruit.spawn(kind))

    def _emit_particles(self, x, y, color, count):
        for _ in range(count):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(100, 340)
            life = random.uniform(0.35, 0.7)
            self.particles.append(
                Particle(
                    x,
                    y,
                    math.cos(angle) * speed,
                    math.sin(angle) * speed - 70,
                    color,
                    random.uniform(3.0, 6.5),
                    life,
                    life,
                )
            )

    def _slice(self, fruit):
        fruit.alive = False
        if fruit.kind == "bomb":
            self.lives -= 1
            self.flash_alpha = 185
            self.shake_timer = 0.32
            self.combo_count = 0
            self.combo_timer = 0.0
            self._emit_particles(fruit.x, fruit.y, (255, 120, 20), 28)
            self._emit_particles(fruit.x, fruit.y, (255, 230, 100), 12)
            self.popups.append(Popup("-1 ЖИЗНЬ!", fruit.x, fruit.y, RED, self.fonts[34]))
            if self.lives <= 0:
                self._end_game()
            return

        self.score += 1
        self.combo_count += 1
        self.combo_timer = COMBO_WINDOW
        self.combo_pos = (fruit.x, fruit.y)

        self.splats.append(Splat(fruit.x, fruit.y, fruit.spec.inner))
        self._emit_particles(fruit.x, fruit.y, fruit.spec.inner, 16)
        self.fruits.append(Fruit.make_half(fruit, -1))
        self.fruits.append(Fruit.make_half(fruit, 1))

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._quit()

            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_p):
                    if self.state == "playing":
                        self.state = "paused"
                    elif self.state == "paused":
                        self.state = "playing"
                        self.prev_mouse = pygame.mouse.get_pos()
                    elif event.key == pygame.K_ESCAPE:
                        self._quit()
                elif self.state in ("menu", "gameover") and event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.reset()

            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                if self.state in ("menu", "gameover"):
                    self.reset()

    def update(self, dt):
        self.time += dt
        if self.state != "playing":
            return

        self.spawn_timer -= dt
        if self.spawn_timer <= 0:
            self._spawn_wave()
            self.spawn_timer = max(0.55, 1.35 - self.score * 0.01)

        cur_mouse = pygame.mouse.get_pos()
        prev_mouse = self.prev_mouse
        speed = math.hypot(cur_mouse[0] - prev_mouse[0], cur_mouse[1] - prev_mouse[1])
        self.prev_mouse = cur_mouse

        if speed >= 1.5:
            self.blade.append(cur_mouse)
        elif self.blade:
            self.blade.popleft()

        slicing = speed >= SLICE_MIN_SPEED
        for fruit in list(self.fruits):
            fruit.update(dt)
            if (
                self.state == "playing"
                and slicing
                and fruit.alive
                and fruit.half_side == 0
                and segment_hits_circle(prev_mouse, cur_mouse, (fruit.x, fruit.y), fruit.spec.radius + 6)
            ):
                self._slice(fruit)

        kept = []
        for fruit in self.fruits:
            if not fruit.alive:
                continue
            if fruit.is_offscreen():
                if fruit.half_side == 0 and fruit.kind != "bomb" and self.state == "playing":
                    self.lives -= 1
                    self.popups.append(Popup("X", fruit.x, HEIGHT - 45, RED, self.fonts[44]))
                    if self.lives <= 0:
                        self._end_game()
                continue
            kept.append(fruit)
        self.fruits = kept

        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                if self.combo_count >= 3:
                    bonus = self.combo_count
                    self.score += bonus
                    self.popups.append(
                        Popup(
                            f"COMBO x{bonus}! +{bonus}",
                            self.combo_pos[0],
                            self.combo_pos[1] - 20,
                            GOLD,
                            self.fonts[34],
                            life=1.1,
                        )
                    )
                self.combo_count = 0

        for p in self.particles:
            p.update(dt)
        for s in self.splats:
            s.update(dt)
        for pop in self.popups:
            pop.update(dt)

        self.particles = [p for p in self.particles if p.life > 0]
        self.splats = [s for s in self.splats if s.life > 0]
        self.popups = [pop for pop in self.popups if pop.life > 0]

        if self.flash_alpha > 0:
            self.flash_alpha = max(0, self.flash_alpha - int(450 * dt))
        if self.shake_timer > 0:
            self.shake_timer = max(0.0, self.shake_timer - dt)

    def _draw_text(self, text, size, x, y, color=WHITE, center=True):
        font = self.fonts[size]
        surf = font.render(text, True, color)
        shadow = font.render(text, True, BLACK)
        rect = surf.get_rect(center=(x, y)) if center else pygame.Rect(x, y, 0, 0)
        self.screen.blit(shadow, rect.move(2, 2))
        self.screen.blit(surf, rect)

    def _draw_fruit(self, fruit, offset):
        base = (
            self.assets.whole[fruit.kind]
            if fruit.half_side == 0
            else self.assets.halves[(fruit.kind, fruit.half_side)]
        )
        rotated = pygame.transform.rotate(base, fruit.angle)
        cx, cy = int(fruit.x) + offset[0], int(fruit.y) + offset[1]
        self.screen.blit(rotated, rotated.get_rect(center=(cx, cy)))

        if fruit.kind == "bomb":
            # pygame.transform.rotate крутит против часовой, поэтому угол берём со знаком минус
            rad = math.radians(-fruit.angle)
            fx, fy = 10.0, -(fruit.spec.radius + 12.0)
            sx = cx + int(fx * math.cos(rad) - fy * math.sin(rad))
            sy = cy + int(fx * math.sin(rad) + fy * math.cos(rad))
            spark_r = 5 + int(math.sin(self.time * 28) * 2)
            pygame.draw.circle(self.screen, (255, 120, 0), (sx, sy), spark_r)
            pygame.draw.circle(self.screen, (255, 245, 140), (sx, sy), max(2, spark_r - 2))

    def _draw_hud(self):
        self._draw_text(f"Счёт: {self.score}", 34, 22, 14, GOLD, center=False)
        self._draw_text(f"Рекорд: {max(self.best_score, self.score)}", 24, 22, 54, WHITE, center=False)

        for i in range(MAX_LIVES):
            cx = WIDTH - 108 + i * 36
            alive = i < self.lives
            pygame.draw.circle(self.screen, BLACK, (cx, 32), 14)
            pygame.draw.circle(self.screen, RED if alive else (70, 52, 42), (cx, 32), 11)
            if not alive:
                pygame.draw.line(self.screen, (150, 40, 40), (cx - 6, 26), (cx + 6, 38), 3)
                pygame.draw.line(self.screen, (150, 40, 40), (cx + 6, 26), (cx - 6, 38), 3)

    def draw(self):
        offset = (random.randint(-7, 7), random.randint(-7, 7)) if self.shake_timer > 0 else (0, 0)
        self.screen.blit(self.assets.background, offset)

        if self.state in ("playing", "paused"):
            for splat in self.splats:
                splat.draw(self.screen, offset)
            for fruit in self.fruits:
                self._draw_fruit(fruit, offset)
            for p in self.particles:
                r = max(1, int(p.radius * (p.life / p.max_life)))
                pygame.draw.circle(self.screen, p.color, (int(p.x) + offset[0], int(p.y) + offset[1]), r)

            pts = list(self.blade)
            for i in range(1, len(pts)):
                w = max(1, int((i / len(pts)) * 10))
                pygame.draw.line(self.screen, BLADE_GLOW, pts[i - 1], pts[i], w + 3)
                pygame.draw.line(self.screen, BLADE_CORE, pts[i - 1], pts[i], max(1, w - 2))

            for pop in self.popups:
                pop.draw(self.screen)

            self._draw_hud()

            if self.flash_alpha > 0:
                self.flash_surf.fill((255, 40, 20, self.flash_alpha))
                self.screen.blit(self.flash_surf, (0, 0))

            if self.state == "paused":
                self.screen.blit(self.overlay, (0, 0))
                self._draw_text("ПАУЗА", 68, WIDTH // 2, HEIGHT // 2 - 25, GOLD)
                self._draw_text("Нажми P или Esc, чтобы продолжить", 24, WIDTH // 2, HEIGHT // 2 + 35)

        elif self.state == "menu":
            self._draw_text("FRUIT NINJA", 68, WIDTH // 2, HEIGHT // 3 - 10, GOLD)
            self._draw_text(f"Лучший результат: {self.best_score}", 24, WIDTH // 2, HEIGHT // 2 - 10)
            self._draw_text("Кликни мышью или нажми Space для старта", 34, WIDTH // 2, HEIGHT * 2 // 3)
            self._draw_text("P / Esc — пауза   |   Не пропускай фрукты и избегай бомб", 24, WIDTH // 2, HEIGHT - 45)

        elif self.state == "gameover":
            self.screen.blit(self.overlay, (0, 0))
            self._draw_text("ИГРА ОКОНЧЕНА", 68, WIDTH // 2, HEIGHT // 4, RED)
            self._draw_text(f"Счёт: {self.score}   |   Рекорд: {self.best_score}", 44, WIDTH // 2, HEIGHT // 2, GOLD)
            self._draw_text("Кликни мышью или нажми Space для рестарта", 24, WIDTH // 2, HEIGHT * 3 // 4)

        pygame.display.flip()

    def run(self):
        while True:
            # ограничиваем dt, чтобы при перетаскивании окна фрукты не телепортировались
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            self.handle_events()
            self.update(dt)
            self.draw()


if __name__ == "__main__":
    FruitNinja().run()