"""
Cloverpit-inspired 2D prototype.

Controls
    Left  / A   turn left
    Right / D   turn right
    Space       interact (spin the slot machine when facing it)
    Esc         quit
"""
from __future__ import annotations

import math
import random
import sys

import pygame

# ---------- Config ----------
WIDTH, HEIGHT = 960, 600
FPS = 60
WINDOW_TITLE = "Cloverpit (prototype)"
ROTATE_SECONDS = 0.28

# ---------- Colors ----------
BG_TOP = (12, 8, 14)
BG_BOTTOM = (28, 18, 30)
HUD_BG = (8, 6, 10)
WALL = (42, 30, 44)
WALL_DARK = (22, 14, 24)
FLOOR = (20, 14, 20)
CEIL = (10, 8, 12)
TEXT = (230, 220, 200)
DIM_TEXT = (140, 130, 120)
GREEN = (90, 180, 100)
RED = (210, 70, 70)
GOLD = (220, 180, 80)
CYAN = (90, 200, 220)
YELLOW = (240, 220, 100)
ACCENT_RED = (190, 60, 80)

DIRECTIONS = ["N", "E", "S", "W"]
WALL_LABELS = {
    "N": "Slot Machine",
    "E": "Phone",
    "S": "Door",
    "W": "Vending",
}

# ---------- Slot machine ----------
REEL_COUNT = 5
ROW_COUNT = 3
SPIN_COST = 1

SYMBOLS = ["cherry", "lemon", "bell", "star", "diamond", "clover"]

# Reel weights — rarer symbols pay more.
SYMBOL_WEIGHTS = {
    "cherry":  30,
    "lemon":   22,
    "bell":    16,
    "star":    12,
    "diamond":  7,
    "clover":   3,
}

# Payouts per match-count: 3, 4, or 5 in a row from the leftmost reel on a payline.
PAYOUTS = {
    "cherry":  {3: 1,   4: 4,   5: 10},
    "lemon":   {3: 2,   4: 6,   5: 20},
    "bell":    {3: 4,   4: 12,  5: 40},
    "star":    {3: 8,   4: 25,  5: 100},
    "diamond": {3: 20,  4: 75,  5: 250},
    "clover":  {3: 50,  4: 200, 5: 1000},
}

# Each payline is a row index per reel (0 = top, 1 = middle, 2 = bottom).
# Classic 5-line layout: 3 horizontals + V + ^.
PAYLINES = [
    [1, 1, 1, 1, 1],  # middle row
    [0, 0, 0, 0, 0],  # top row
    [2, 2, 2, 2, 2],  # bottom row
    [0, 1, 2, 1, 0],  # V shape
    [2, 1, 0, 1, 2],  # ^ shape
]

LINE_COLORS = [
    (230,  90,  90),  # red
    ( 90, 180, 230),  # blue
    (230, 180,  80),  # gold
    (200,  90, 230),  # purple
    ( 90, 220, 130),  # green
]


# ============================================================
# State
# ============================================================
class GameState:
    def __init__(self) -> None:
        self.money = 10
        self.debt = 50
        self.direction_idx = 0
        self.previous_direction_idx = 0
        self.rotation_progress = 1.0  # 1.0 = settled
        self.rotation_dir = 0
        self.message = ""
        self.message_timer = 0.0

    @property
    def direction(self) -> str:
        return DIRECTIONS[self.direction_idx]

    @property
    def previous_direction(self) -> str:
        return DIRECTIONS[self.previous_direction_idx]

    @property
    def is_rotating(self) -> bool:
        return self.rotation_progress < 1.0

    def rotate(self, delta: int) -> None:
        if self.is_rotating:
            return
        self.previous_direction_idx = self.direction_idx
        self.direction_idx = (self.direction_idx + delta) % len(DIRECTIONS)
        self.rotation_progress = 0.0
        self.rotation_dir = delta

    def show_message(self, text: str, duration: float = 2.5) -> None:
        self.message = text
        self.message_timer = duration

    def update(self, dt: float) -> None:
        if self.is_rotating:
            self.rotation_progress = min(1.0, self.rotation_progress + dt / ROTATE_SECONDS)
        if self.message_timer > 0:
            self.message_timer -= dt
            if self.message_timer <= 0:
                self.message = ""


# ============================================================
# Slot machine
# ============================================================
class SlotMachine:
    def __init__(self) -> None:
        # grid[reel][row]
        self.grid: list[list[str]] = [
            [self._random_symbol() for _ in range(ROW_COUNT)] for _ in range(REEL_COUNT)
        ]
        self.spinning = [False] * REEL_COUNT
        self.spin_timers = [0.0] * REEL_COUNT
        self.spin_total = [0.0] * REEL_COUNT
        self.symbol_anim = [random.random() * 10 for _ in range(REEL_COUNT)]
        self.last_payout = 0
        # (line_idx, symbol, count, amount)
        self.last_results: list[tuple[int, str, int, int]] = []
        self.win_cells: set[tuple[int, int]] = set()  # (reel, row)
        self.win_flash = 0.0

    @staticmethod
    def _random_symbol() -> str:
        symbols = list(SYMBOL_WEIGHTS.keys())
        weights = list(SYMBOL_WEIGHTS.values())
        return random.choices(symbols, weights=weights, k=1)[0]

    @property
    def is_spinning(self) -> bool:
        return any(self.spinning)

    def try_spin(self, state: GameState) -> None:
        if self.is_spinning:
            return
        if state.money < SPIN_COST:
            state.show_message("not enough money", 1.6)
            return
        state.money -= SPIN_COST
        self.last_payout = 0
        self.last_results = []
        self.win_cells = set()
        for i in range(REEL_COUNT):
            self.spinning[i] = True
            self.spin_timers[i] = 0.0
            self.spin_total[i] = 0.8 + i * 0.32 + random.uniform(0, 0.12)

    def update(self, dt: float, state: GameState) -> None:
        any_just_stopped = False
        for r in range(REEL_COUNT):
            if not self.spinning[r]:
                continue
            self.spin_timers[r] += dt
            self.symbol_anim[r] += dt * 26
            base = self.symbol_anim[r]
            for row in range(ROW_COUNT):
                self.grid[r][row] = SYMBOLS[int(base + row * 1.7) % len(SYMBOLS)]
            if self.spin_timers[r] >= self.spin_total[r]:
                self.spinning[r] = False
                for row in range(ROW_COUNT):
                    self.grid[r][row] = self._random_symbol()
                any_just_stopped = True
        if any_just_stopped and not self.is_spinning:
            self._evaluate(state)
        if self.win_flash > 0:
            self.win_flash = max(0.0, self.win_flash - dt)

    def _evaluate(self, state: GameState) -> None:
        total = 0
        wins: list[tuple[int, str, int, int]] = []
        cells: set[tuple[int, int]] = set()
        for line_idx, line in enumerate(PAYLINES):
            symbol = self.grid[0][line[0]]
            count = 1
            for r in range(1, REEL_COUNT):
                if self.grid[r][line[r]] == symbol:
                    count += 1
                else:
                    break
            if count >= 3:
                amount = PAYOUTS[symbol].get(count, 0)
                total += amount
                wins.append((line_idx, symbol, count, amount))
                for r in range(count):
                    cells.add((r, line[r]))
        self.last_payout = total
        self.last_results = wins
        self.win_cells = cells
        if total > 0:
            state.money += total
            self.win_flash = 1.6
            if len(wins) == 1:
                _, sym, cnt, amt = wins[0]
                state.show_message(f"{cnt}x {sym.upper()}  +${amt}", 2.6)
            else:
                state.show_message(f"{len(wins)} LINES!  +${total}", 2.8)


# ============================================================
# Drawing helpers
# ============================================================
def make_gradient_surface(w: int, h: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> pygame.Surface:
    surf = pygame.Surface((w, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        r = int(top[0] * (1 - t) + bottom[0] * t)
        g = int(top[1] * (1 - t) + bottom[1] * t)
        b = int(top[2] * (1 - t) + bottom[2] * t)
        pygame.draw.line(surf, (r, g, b), (0, y), (w, y))
    return surf


def draw_text(surface: pygame.Surface, text: str, pos: tuple[int, int], font: pygame.font.Font,
              color: tuple[int, int, int] = TEXT, center: bool = False) -> None:
    img = font.render(text, True, color)
    rect = img.get_rect()
    if center:
        rect.center = pos
    else:
        rect.topleft = pos
    surface.blit(img, rect)


def draw_symbol(surface: pygame.Surface, symbol: str, rect: pygame.Rect) -> None:
    cx, cy = rect.center
    s = min(rect.w, rect.h) * 0.32

    if symbol == "cherry":
        pygame.draw.circle(surface, RED, (int(cx - s * 0.45), int(cy + s * 0.25)), int(s * 0.5))
        pygame.draw.circle(surface, RED, (int(cx + s * 0.45), int(cy + s * 0.25)), int(s * 0.5))
        pygame.draw.line(surface, GREEN, (cx - 4, cy - s * 0.7), (cx - s * 0.4, cy - s * 0.1), 3)
        pygame.draw.line(surface, GREEN, (cx + 4, cy - s * 0.7), (cx + s * 0.4, cy - s * 0.1), 3)

    elif symbol == "lemon":
        pygame.draw.ellipse(surface, YELLOW, (cx - s * 0.8, cy - s * 0.55, s * 1.6, s * 1.1))
        pygame.draw.ellipse(surface, (200, 180, 70), (cx - s * 0.8, cy - s * 0.55, s * 1.6, s * 1.1), 2)

    elif symbol == "bell":
        pts = [
            (cx - s * 0.7, cy + s * 0.45),
            (cx - s * 0.55, cy - s * 0.4),
            (cx + s * 0.55, cy - s * 0.4),
            (cx + s * 0.7, cy + s * 0.45),
        ]
        pygame.draw.polygon(surface, GOLD, pts)
        pygame.draw.line(surface, (130, 100, 40), (cx - s * 0.7, cy + s * 0.45), (cx + s * 0.7, cy + s * 0.45), 3)
        pygame.draw.circle(surface, GOLD, (int(cx), int(cy + s * 0.65)), int(s * 0.18))

    elif symbol == "star":
        pts = []
        for i in range(10):
            angle = -math.pi / 2 + i * math.pi / 5
            r = s * (1.0 if i % 2 == 0 else 0.45)
            pts.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
        pygame.draw.polygon(surface, YELLOW, pts)

    elif symbol == "diamond":
        pts = [(cx, cy - s), (cx + s * 0.75, cy), (cx, cy + s), (cx - s * 0.75, cy)]
        pygame.draw.polygon(surface, CYAN, pts)
        pygame.draw.polygon(surface, (200, 240, 255), pts, 2)

    elif symbol == "clover":
        for dx, dy in [(-s * 0.42, -s * 0.32), (s * 0.42, -s * 0.32),
                       (-s * 0.42, s * 0.32), (s * 0.42, s * 0.32)]:
            pygame.draw.circle(surface, GREEN, (int(cx + dx), int(cy + dy)), int(s * 0.42))
        pygame.draw.line(surface, (60, 100, 60), (cx, cy + int(s * 0.1)), (cx, int(cy + s)), 4)


def draw_room_background(surface: pygame.Surface, gradient: pygame.Surface) -> None:
    sw, sh = surface.get_size()
    surface.blit(gradient, (0, 0))
    # floor
    pygame.draw.polygon(surface, FLOOR, [
        (0, sh), (sw, sh), (int(sw * 0.78), int(sh * 0.74)), (int(sw * 0.22), int(sh * 0.74))
    ])
    # ceiling
    pygame.draw.polygon(surface, CEIL, [
        (0, 0), (sw, 0), (int(sw * 0.78), int(sh * 0.18)), (int(sw * 0.22), int(sh * 0.18))
    ])
    # back wall
    wall_rect = pygame.Rect(int(sw * 0.22), int(sh * 0.18), int(sw * 0.56), int(sh * 0.56))
    pygame.draw.rect(surface, WALL, wall_rect)
    pygame.draw.rect(surface, WALL_DARK, wall_rect, 5)


# ============================================================
# Walls
# ============================================================
class Wall:
    def __init__(self, label: str) -> None:
        self.label = label

    def update(self, dt: float, state: GameState, events: list[pygame.event.Event]) -> None:
        pass

    def draw(self, surface: pygame.Surface, state: GameState, fonts: dict) -> None:
        pass


class SlotWall(Wall):
    def __init__(self, machine: SlotMachine) -> None:
        super().__init__("Slot Machine")
        self.machine = machine

    def update(self, dt, state, events):
        for e in events:
            if e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE:
                self.machine.try_spin(state)
        self.machine.update(dt, state)

    def draw(self, surface, state, fonts):
        sw, sh = surface.get_size()
        cab = pygame.Rect(sw // 2 - 245, 110, 490, 405)
        pygame.draw.rect(surface, (54, 28, 32), cab, border_radius=14)
        pygame.draw.rect(surface, ACCENT_RED, cab, 4, border_radius=14)
        # marquee
        marquee = pygame.Rect(cab.x + 20, cab.y + 14, cab.w - 40, 38)
        pygame.draw.rect(surface, (28, 14, 18), marquee, border_radius=8)
        pygame.draw.rect(surface, GOLD, marquee, 2, border_radius=8)
        draw_text(surface, "CLOVER 777", marquee.center, fonts["big"], GOLD, center=True)

        # 5x3 grid
        cell_w, cell_h = 78, 76
        gap = 5
        grid_w = REEL_COUNT * cell_w + (REEL_COUNT - 1) * gap
        grid_h = ROW_COUNT * cell_h + (ROW_COUNT - 1) * gap
        gx = sw // 2 - grid_w // 2
        gy = marquee.bottom + 14
        # frame around grid
        frame = pygame.Rect(gx - 8, gy - 8, grid_w + 16, grid_h + 16)
        pygame.draw.rect(surface, (12, 8, 14), frame, border_radius=6)
        pygame.draw.rect(surface, DIM_TEXT, frame, 2, border_radius=6)

        win_pulse = abs(math.sin(self.machine.win_flash * 6.5)) if self.machine.win_flash > 0 else 0.0
        for r in range(REEL_COUNT):
            for row in range(ROW_COUNT):
                cx_ = gx + r * (cell_w + gap)
                cy_ = gy + row * (cell_h + gap)
                cell_rect = pygame.Rect(cx_, cy_, cell_w, cell_h)
                pygame.draw.rect(surface, (16, 12, 18), cell_rect, border_radius=4)
                if (r, row) in self.machine.win_cells and win_pulse > 0:
                    glow = (
                        int(70 + 170 * win_pulse),
                        int(55 + 120 * win_pulse),
                        int(20 +  60 * win_pulse),
                    )
                    pygame.draw.rect(surface, glow, cell_rect, 3, border_radius=4)
                else:
                    pygame.draw.rect(surface, (50, 40, 50), cell_rect, 1, border_radius=4)
                draw_symbol(surface, self.machine.grid[r][row], cell_rect)

        # winning paylines drawn over the grid
        if not self.machine.is_spinning:
            for line_idx, _sym, count, _amt in self.machine.last_results:
                line = PAYLINES[line_idx]
                color = LINE_COLORS[line_idx % len(LINE_COLORS)]
                pts = []
                for r in range(count):
                    px = gx + r * (cell_w + gap) + cell_w // 2
                    py = gy + line[r] * (cell_h + gap) + cell_h // 2
                    pts.append((px, py))
                if len(pts) >= 2:
                    pygame.draw.lines(surface, color, False, pts, 4)
                    pygame.draw.circle(surface, color, pts[0], 6)
                    pygame.draw.circle(surface, color, pts[-1], 6)

        # status
        status_y = frame.bottom + 16
        if self.machine.is_spinning:
            draw_text(surface, "spinning...", (sw // 2, status_y),
                      fonts["med"], DIM_TEXT, center=True)
        else:
            draw_text(surface, f"[SPACE] spin   -${SPIN_COST}",
                      (sw // 2, status_y), fonts["med"], TEXT, center=True)

        if self.machine.last_payout > 0 and not self.machine.is_spinning:
            draw_text(surface, f"WIN  +${self.machine.last_payout}",
                      (sw // 2, status_y + 26), fonts["med"], GOLD, center=True)


class PhoneWall(Wall):
    def __init__(self) -> None:
        super().__init__("Phone")

    def draw(self, surface, state, fonts):
        sw, sh = surface.get_size()
        body = pygame.Rect(sw // 2 - 120, 170, 240, 300)
        pygame.draw.rect(surface, (38, 32, 38), body, border_radius=14)
        pygame.draw.rect(surface, DIM_TEXT, body, 3, border_radius=14)
        # receiver
        rec = pygame.Rect(sw // 2 - 90, 190, 180, 42)
        pygame.draw.rect(surface, (60, 54, 60), rec, border_radius=22)
        pygame.draw.circle(surface, (30, 24, 30), (rec.left + 14, rec.centery), 8)
        pygame.draw.circle(surface, (30, 24, 30), (rec.right - 14, rec.centery), 8)
        # keypad
        for row in range(4):
            for col in range(3):
                bx = sw // 2 - 75 + col * 50
                by = 260 + row * 45
                pygame.draw.rect(surface, (70, 64, 70), (bx, by, 38, 38), border_radius=4)
                pygame.draw.rect(surface, (20, 16, 20), (bx, by, 38, 38), 1, border_radius=4)
        # cord
        pygame.draw.line(surface, (40, 34, 40), (body.centerx, body.bottom), (body.centerx, body.bottom + 30), 4)

        draw_text(surface, f"DEBT  ${state.debt}", (sw // 2, 510), fonts["big"], RED, center=True)
        draw_text(surface, "(no calls. yet.)", (sw // 2, 550), fonts["small"], DIM_TEXT, center=True)


class DoorWall(Wall):
    def __init__(self) -> None:
        super().__init__("Door")

    def draw(self, surface, state, fonts):
        sw, sh = surface.get_size()
        door = pygame.Rect(sw // 2 - 110, 130, 220, 380)
        pygame.draw.rect(surface, (66, 40, 28), door, border_radius=4)
        pygame.draw.rect(surface, (28, 16, 10), door, 4, border_radius=4)
        # panels
        for i in range(2):
            for j in range(2):
                p = pygame.Rect(door.x + 22 + j * 88, door.y + 24 + i * 168, 70, 148)
                pygame.draw.rect(surface, (44, 26, 18), p, border_radius=3)
                pygame.draw.rect(surface, (20, 10, 6), p, 2, border_radius=3)
        # knob
        pygame.draw.circle(surface, (210, 180, 110), (door.right - 28, door.centery), 9)
        pygame.draw.circle(surface, (140, 110, 60), (door.right - 28, door.centery), 9, 2)
        # peephole
        pygame.draw.circle(surface, (10, 8, 10), (door.centerx, door.y + 60), 6)
        draw_text(surface, "locked.", (sw // 2, 540), fonts["med"], DIM_TEXT, center=True)


class VendingWall(Wall):
    def __init__(self) -> None:
        super().__init__("Vending")

    def draw(self, surface, state, fonts):
        sw, sh = surface.get_size()
        m = pygame.Rect(sw // 2 - 150, 130, 300, 400)
        pygame.draw.rect(surface, (28, 50, 38), m, border_radius=8)
        pygame.draw.rect(surface, GREEN, m, 3, border_radius=8)
        win = pygame.Rect(m.x + 20, m.y + 24, m.w - 40, 248)
        pygame.draw.rect(surface, (12, 22, 16), win, border_radius=4)
        pygame.draw.rect(surface, (40, 70, 50), win, 2, border_radius=4)
        # shelves with charms
        for r in range(3):
            shelf_y = win.y + 50 + r * 70
            pygame.draw.line(surface, (40, 70, 50), (win.x + 4, shelf_y + 24), (win.right - 4, shelf_y + 24), 2)
            for c in range(3):
                draw_symbol(surface, "clover", pygame.Rect(win.x + 14 + c * 60, shelf_y - 24, 50, 50))
        # slot
        pygame.draw.rect(surface, (10, 10, 10), (m.x + 30, m.bottom - 100, m.w - 60, 24), border_radius=4)
        draw_text(surface, "CHARMS", (sw // 2, m.bottom - 60), fonts["med"], GREEN, center=True)
        draw_text(surface, "(coming soon)", (sw // 2, m.bottom - 30), fonts["small"], DIM_TEXT, center=True)


# ============================================================
# Main
# ============================================================
def main() -> None:
    pygame.init()
    pygame.display.set_caption(WINDOW_TITLE)
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    clock = pygame.time.Clock()

    fonts = {
        "small": pygame.font.SysFont("couriernew,courier,monospace", 15),
        "med":   pygame.font.SysFont("couriernew,courier,monospace", 22, bold=True),
        "big":   pygame.font.SysFont("couriernew,courier,monospace", 32, bold=True),
        "huge":  pygame.font.SysFont("couriernew,courier,monospace", 56, bold=True),
    }

    gradient = make_gradient_surface(WIDTH, HEIGHT, BG_TOP, BG_BOTTOM)

    state = GameState()
    machine = SlotMachine()
    walls: dict[str, Wall] = {
        "N": SlotWall(machine),
        "E": PhoneWall(),
        "S": DoorWall(),
        "W": VendingWall(),
    }

    scene_a = pygame.Surface((WIDTH, HEIGHT))
    scene_b = pygame.Surface((WIDTH, HEIGHT))

    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0

        events = pygame.event.get()
        for e in events:
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif e.key in (pygame.K_LEFT, pygame.K_a):
                    state.rotate(-1)
                elif e.key in (pygame.K_RIGHT, pygame.K_d):
                    state.rotate(1)

        # Only the focused wall receives interactions / updates
        if not state.is_rotating:
            walls[state.direction].update(dt, state, events)
        else:
            # Keep the slot reels animating even mid-turn so it doesn't freeze visibly
            machine.update(dt, state)

        state.update(dt)

        # ----- Render scene(s) -----
        draw_room_background(scene_a, gradient)
        walls[state.direction].draw(scene_a, state, fonts)

        if state.is_rotating:
            draw_room_background(scene_b, gradient)
            walls[state.previous_direction].draw(scene_b, state, fonts)

            t = state.rotation_progress
            t_ease = 1 - (1 - t) ** 3  # cubic ease-out
            d = state.rotation_dir
            prev_x = int(-WIDTH * t_ease * d)
            curr_x = int(WIDTH * d - WIDTH * t_ease * d)
            screen.blit(scene_b, (prev_x, 0))
            screen.blit(scene_a, (curr_x, 0))
        else:
            screen.blit(scene_a, (0, 0))

        # ----- HUD -----
        hud = pygame.Rect(0, 0, WIDTH, 42)
        pygame.draw.rect(screen, HUD_BG, hud)
        pygame.draw.line(screen, GOLD, (0, 42), (WIDTH, 42), 1)
        draw_text(screen, f"$ {state.money}", (16, 10), fonts["med"], GOLD)
        draw_text(screen, f"DEBT ${state.debt}", (WIDTH - 180, 10), fonts["med"], RED)
        # center: arrows + label
        label = WALL_LABELS[state.direction]
        draw_text(screen, f"<     {label}     >", (WIDTH // 2, 21), fonts["med"], TEXT, center=True)

        # ----- Bottom hints -----
        pygame.draw.rect(screen, HUD_BG, (0, HEIGHT - 28, WIDTH, 28))
        pygame.draw.line(screen, (40, 32, 40), (0, HEIGHT - 28), (WIDTH, HEIGHT - 28), 1)
        draw_text(screen, "[<- ->] turn   [SPACE] interact   [ESC] quit",
                  (WIDTH // 2, HEIGHT - 14), fonts["small"], DIM_TEXT, center=True)

        # ----- Floating message -----
        if state.message and state.message_timer > 0:
            msg = fonts["big"].render(state.message, True, GOLD)
            mr = msg.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 60))
            bg = pygame.Rect(mr.x - 18, mr.y - 10, mr.w + 36, mr.h + 20)
            pygame.draw.rect(screen, HUD_BG, bg, border_radius=8)
            pygame.draw.rect(screen, GOLD, bg, 2, border_radius=8)
            screen.blit(msg, mr)

        pygame.display.flip()

    pygame.quit()
    sys.exit(0)


if __name__ == "__main__":
    main()
