"""VOIDLIGHT - a neon arena survival shooter. Run with --selftest for a headless smoke test."""
import array, math, os, random, sys
import pygame as pg

W, H = 1280, 720
V = pg.Vector2
SAVE = os.path.join(os.path.expanduser("~"), ".voidlight_hiscore")
CYAN, WHITE = (80, 240, 255), (255, 255, 255)

KINDS = {  # radius, hp, speed, color, score, polygon sides
    "chaser": (13, 1, 170, (255, 60, 140), 100, 3),
    "weaver": (12, 1, 200, (255, 230, 70), 150, 4),
    "sniper": (16, 3, 110, (180, 90, 255), 250, 6),
    "brute":  (26, 8, 75, (255, 140, 40), 400, 4),
    "mini":   (8, 1, 250, (255, 140, 40), 50, 3),
}
PICKUPS = {"T": ((120, 255, 120), "TRIPLE"), "R": ((255, 90, 90), "RAPID"), "S": ((90, 160, 255), "SHIELD")}


def load_hi():
    try:
        with open(SAVE) as f:
            return int(f.read())
    except (OSError, ValueError):
        return 0


def save_hi(v):
    try:
        with open(SAVE, "w") as f:
            f.write(str(v))
    except OSError:
        pass


class Sfx:
    SR = 22050

    def __init__(self):
        self.s = {}
        try:
            pg.mixer.init(self.SR, -16, 1, 512, allowedchanges=0)
        except pg.error:
            return  # no audio device: play silently
        for name, args in {
            "shoot": (900, 300, 0.06, 0.10, 0.1), "boom": (220, 30, 0.40, 0.35, 0.7),
            "hit": (320, 120, 0.06, 0.15, 0.3), "power": (400, 1400, 0.30, 0.25, 0.0),
            "dash": (700, 150, 0.18, 0.20, 0.5), "hurt": (160, 25, 0.70, 0.45, 0.6),
            "eshoot": (500, 800, 0.12, 0.12, 0.0), "wave": (300, 900, 0.50, 0.20, 0.0),
        }.items():
            self.s[name] = self.synth(*args)

    def synth(self, f0, f1, dur, vol, noise):
        n, buf, ph = int(self.SR * dur), array.array("h"), 0.0
        for i in range(n):
            t = i / n
            ph += math.tau * (f0 + (f1 - f0) * t) / self.SR
            s = (1 - noise) * math.sin(ph) + noise * random.uniform(-1, 1)
            buf.append(int(s * vol * (1 - t) ** 2 * 32767))
        return pg.mixer.Sound(buffer=buf.tobytes())

    def play(self, name):
        if name in self.s:
            self.s[name].play()


def poly(surf, col, pos, r, sides, ang, w=2):
    pts = [(pos.x + math.cos(ang + i * math.tau / sides) * r, pos.y + math.sin(ang + i * math.tau / sides) * r)
           for i in range(sides)]
    pg.draw.polygon(surf, col, pts, w)


class Bullet:
    def __init__(self, pos, vel, enemy=False):
        self.pos, self.vel, self.enemy = V(pos), V(vel), enemy
        self.life, self.r = (5.0, 6) if enemy else (1.2, 3)


class Enemy:
    def __init__(self, kind, pos):
        self.kind, self.pos, self.vel = kind, V(pos), V()
        self.r, self.hp, self.spd, self.col, self.score, self.sides = KINDS[kind]
        self.t, self.flash, self.ang, self.cool = random.uniform(0, 9), 0.0, 0.0, random.uniform(1.5, 3)

    def update(self, g, dt):
        to = g.pos - self.pos
        d = to.length() or 1
        dirv = to / d
        perp = V(-dirv.y, dirv.x)
        self.t += dt
        self.flash -= dt
        if self.kind == "weaver":
            self.vel = dirv * self.spd + perp * math.sin(self.t * 5) * self.spd
            self.ang += dt * 4
        elif self.kind == "sniper":
            want = dirv if d > 420 else -dirv if d < 300 else perp * 0.7
            self.vel += (want * self.spd - self.vel) * min(1, 2 * dt)
            self.ang += dt
            self.cool -= dt
            if self.cool <= 0:
                self.cool = max(1.2, 2.6 - g.wave * 0.08)
                g.bullets.append(Bullet(self.pos, dirv * 330, True))
                g.sfx.play("eshoot")
        else:
            self.vel += (dirv * self.spd - self.vel) * min(1, 3 * dt)
            self.ang = math.atan2(dirv.y, dirv.x) if self.kind != "brute" else self.ang + dt * 0.8
        self.pos += self.vel * dt

    def draw(self, surf):
        col = WHITE if self.flash > 0 else self.col
        poly(surf, col, self.pos, self.r, self.sides, self.ang, 3)
        if self.kind == "brute":
            poly(surf, col, self.pos, self.r * 0.5, 4, -self.ang * 2, 2)
        elif self.kind == "sniper":
            pg.draw.circle(surf, col, self.pos, max(2, 7 * (1 - self.cool / 2.6)))


class Game:
    def __init__(self, sfx):
        self.sfx, self.hi, self.state = sfx, load_hi(), "menu"
        self.stars = [[random.uniform(0, W), random.uniform(0, H), random.choice((1, 2, 3))] for _ in range(170)]
        self.bg = pg.Surface((W, H))
        self.bg.fill((6, 6, 16))
        for x in range(0, W, 64):
            pg.draw.line(self.bg, (16, 16, 38), (x, 0), (x, H))
        for y in range(0, H, 64):
            pg.draw.line(self.bg, (16, 16, 38), (0, y), (W, y))
        self.reset()

    def reset(self):
        self.pos, self.vel, self.aim = V(W / 2, H / 2), V(), 0.0
        self.lives, self.score, self.mult, self.combo_t, self.wave = 3, 0, 1, 0.0, 0
        self.enemies, self.bullets, self.parts, self.rings, self.pickups, self.pending = [], [], [], [], [], []
        self.queue, self.spawn_t, self.cool, self.dash_cd, self.dash_t, self.inv = [], 0.0, 0.0, 0.0, 0.0, 0.0
        self.shield, self.power, self.shake, self.banner, self.new_hi = False, {"T": 0.0, "R": 0.0}, 0.0, 0.0, False
        self.next_wave()

    def next_wave(self):
        self.wave += 1
        pool = ["chaser"] * 4 + ["weaver"] * 3 * (self.wave >= 2) + ["sniper"] * 2 * (self.wave >= 3) + ["brute"] * (self.wave >= 4)
        self.queue = [random.choice(pool) for _ in range(4 + self.wave * 3)] + ["brute"] * (self.wave // 5)
        self.banner, self.spawn_t = 2.0, 1.2
        if self.wave > 1:
            self.sfx.play("wave")

    def edge_point(self):
        for _ in range(20):
            p = V(random.choice((40, W - 40)), random.uniform(40, H - 40)) if random.random() < 0.5 else \
                V(random.uniform(40, W - 40), random.choice((40, H - 40)))
            if p.distance_to(self.pos) > 280:
                break
        return p

    def burst(self, pos, col, n, speed=350, life=0.6):
        for _ in range(n):
            a, s = random.uniform(0, math.tau), random.uniform(0.2, 1) * speed
            self.parts.append([V(pos), V(math.cos(a), math.sin(a)) * s, life * random.uniform(0.5, 1), col])

    def update(self, dt, move, aim_pos, firing, dash):
        for k in self.power:
            self.power[k] = max(0.0, self.power[k] - dt)
        self.shake = max(0.0, self.shake - dt * 40)
        self.banner = max(0.0, self.banner - dt)
        # spawning: enemies telegraph for 0.7s before appearing
        self.spawn_t -= dt
        if self.queue and self.spawn_t <= 0:
            self.spawn_t = max(0.22, 1.0 - self.wave * 0.06)
            self.pending.append([self.queue.pop(), self.edge_point(), 0.7])
        for p in self.pending:
            p[2] -= dt
            if p[2] <= 0:
                self.enemies.append(Enemy(p[0], p[1]))
        self.pending = [p for p in self.pending if p[2] > 0]
        if not (self.queue or self.pending or self.enemies):
            self.next_wave()
        # player
        if move.length_squared():
            move = move.normalize()
        self.dash_cd -= dt
        self.dash_t -= dt
        self.inv -= dt
        if dash and self.dash_cd <= 0:
            d = move if move.length_squared() else V(math.cos(self.aim), math.sin(self.aim))
            self.vel, self.dash_t, self.dash_cd = d * 1500, 0.16, 0.9
            self.sfx.play("dash")
        if self.dash_t > 0:
            self.parts.append([V(self.pos), -self.vel * 0.1, 0.3, CYAN])
        else:
            self.vel += (move * 430 - self.vel) * min(1, 10 * dt)
        self.pos += self.vel * dt
        self.pos.x, self.pos.y = max(20, min(W - 20, self.pos.x)), max(20, min(H - 20, self.pos.y))
        to = V(aim_pos) - self.pos
        if to.length_squared() > 1:
            self.aim = math.atan2(to.y, to.x)
        self.cool -= dt
        if firing and self.cool <= 0:
            self.cool = 0.05 if self.power["R"] else 0.11
            for a in ((-0.16, 0, 0.16) if self.power["T"] else (random.uniform(-0.03, 0.03),)):
                d = V(math.cos(self.aim + a), math.sin(self.aim + a))
                self.bullets.append(Bullet(self.pos + d * 18, d * 1050))
            self.sfx.play("shoot")
        # bullets & enemies
        for b in self.bullets:
            b.pos += b.vel * dt
            b.life -= dt
        for e in self.enemies:
            e.update(self, dt)
        es = self.enemies
        for i, a in enumerate(es):  # keep enemies from stacking into one blob
            for b in es[i + 1:]:
                d, m = a.pos - b.pos, a.r + b.r
                l2 = d.length_squared()
                if 0 < l2 < m * m:
                    l = math.sqrt(l2)
                    push = d * ((m - l) / l * 0.5)
                    a.pos += push
                    b.pos -= push
        for b in self.bullets:
            if b.enemy or b.life <= 0:
                continue
            for e in self.enemies:
                if e.hp > 0 and b.pos.distance_squared_to(e.pos) < (e.r + b.r) ** 2:
                    b.life, e.flash = 0, 0.06
                    e.hp -= 1
                    e.pos += b.vel.normalize() * (2 if e.kind == "brute" else 6)
                    self.burst(b.pos, e.col, 4, 200, 0.3)
                    self.sfx.play("hit")
                    break
        dead = [e for e in self.enemies if e.hp <= 0]
        self.enemies = [e for e in self.enemies if e.hp > 0]
        for e in dead:
            self.kill(e)
        if self.inv <= 0 and self.dash_t <= 0:
            if any(e.pos.distance_squared_to(self.pos) < (e.r + 9) ** 2 for e in self.enemies):
                self.hurt()
            for b in self.bullets:
                if b.enemy and b.life > 0 and b.pos.distance_squared_to(self.pos) < (b.r + 7) ** 2:
                    b.life = 0
                    self.hurt()
                    break
        self.bullets = [b for b in self.bullets if b.life > 0 and -20 < b.pos.x < W + 20 and -20 < b.pos.y < H + 20]
        # pickups, particles, combo
        for p in self.pickups:
            p[1] -= dt
            if p[1] > 0 and p[0].distance_to(self.pos) < 30:
                p[1] = 0
                self.sfx.play("power")
                self.rings.append([V(p[0]), 10, 120, PICKUPS[p[2]][0]])
                if p[2] == "S":
                    self.shield = True
                else:
                    self.power[p[2]] = 9.0
        self.pickups = [p for p in self.pickups if p[1] > 0]
        for p in self.parts:
            p[0] += p[1] * dt
            p[1] *= max(0, 1 - 3 * dt)
            p[2] -= dt
        self.parts = [p for p in self.parts if p[2] > 0]
        for r in self.rings:
            r[1] += 500 * dt
        self.rings = [r for r in self.rings if r[1] < r[2]]
        self.combo_t -= dt
        if self.combo_t <= 0:
            self.mult = 1

    def kill(self, e, scored=True):
        if scored:
            self.score += e.score * self.mult
            self.mult, self.combo_t = min(8, self.mult + 1), 1.6
            if random.random() < 0.09 + 0.1 * (e.kind == "brute"):
                self.pickups.append([V(e.pos), 8.0, random.choice("TRS")])
        self.burst(e.pos, e.col, 40 if e.kind == "brute" else 18)
        self.rings.append([V(e.pos), e.r, e.r * 5, e.col])
        self.shake = min(14, self.shake + (8 if e.kind == "brute" else 3))
        self.sfx.play("boom")
        if e.kind == "brute" and scored:
            for i in range(3):
                a = i * math.tau / 3
                self.enemies.append(Enemy("mini", e.pos + V(math.cos(a), math.sin(a)) * 20))

    def hurt(self):
        self.shake, self.inv = 18, 2.0
        self.rings.append([V(self.pos), 10, 260, CYAN])
        self.bullets = [b for b in self.bullets if not b.enemy]
        for e in [e for e in self.enemies if e.pos.distance_to(self.pos) < 220]:
            self.enemies.remove(e)
            self.kill(e, scored=False)
        if self.shield:
            self.shield = False
            self.sfx.play("power")
            return
        self.lives -= 1
        self.mult = 1
        self.sfx.play("hurt")
        self.burst(self.pos, CYAN, 50, 500, 1.0)
        if self.lives <= 0:
            self.state = "over"
            if self.score > self.hi:
                self.hi, self.new_hi = self.score, True
                save_hi(self.hi)

    def draw(self, surf, font):
        surf.blit(self.bg, (0, 0))
        for s in self.stars:
            s[0] = (s[0] - self.vel.x * 0.004 * s[2] - 4 * s[2] * 0.016) % W
            s[1] = (s[1] - self.vel.y * 0.004 * s[2]) % H
            c = 50 + s[2] * 45
            surf.fill((c, c, c + 30), (s[0], s[1], s[2], s[2]))
        if self.state == "menu":
            return
        for p in self.pending:
            k = KINDS[p[0]]
            pg.draw.circle(surf, k[3], p[1], k[0] + p[2] * 50, 2)
        for r in self.rings:
            f = 1 - r[1] / r[2]
            pg.draw.circle(surf, [int(c * f) for c in r[3]], r[0], r[1], max(1, int(4 * f)))
        for p in self.parts:
            pg.draw.line(surf, p[3], p[0], p[0] - p[1] * 0.03, 2)
        for p in self.pickups:
            if p[1] > 2 or int(p[1] * 8) % 2:
                col = PICKUPS[p[2]][0]
                poly(surf, col, p[0], 16, 6, pg.time.get_ticks() / 500, 2)
                t = font(22).render(p[2], True, col)
                surf.blit(t, t.get_rect(center=p[0]))
        for e in self.enemies:
            e.draw(surf)
        for b in self.bullets:
            if b.enemy:
                pg.draw.circle(surf, (255, 80, 200), b.pos, b.r, 2)
            else:
                pg.draw.line(surf, (200, 255, 255), b.pos, b.pos - b.vel * 0.012, 3)
        if self.state == "play" or self.state == "paused":
            if self.inv <= 0 or int(self.inv * 12) % 2:
                ca, sa = math.cos(self.aim), math.sin(self.aim)
                pts = [(self.pos.x + x * ca - y * sa, self.pos.y + x * sa + y * ca)
                       for x, y in ((18, 0), (-12, -11), (-5, 0), (-12, 11))]
                pg.draw.polygon(surf, CYAN, pts, 3)
                if self.shield:
                    pg.draw.circle(surf, PICKUPS["S"][0], self.pos, 24, 2)
            if self.dash_cd > 0:
                pg.draw.arc(surf, (60, 120, 140), (self.pos.x - 28, self.pos.y - 28, 56, 56),
                            0, math.tau * (1 - self.dash_cd / 0.9), 2)

    def hud(self, surf, font):
        surf.blit(font(40).render(f"{self.score:,}", True, WHITE), (24, 18))
        if self.mult > 1:
            surf.blit(font(30).render(f"x{self.mult}", True, (255, 230, 70)), (26, 54))
        t = font(28).render(f"WAVE {self.wave}   BEST {max(self.hi, self.score):,}", True, (150, 150, 190))
        surf.blit(t, t.get_rect(midtop=(W / 2, 20)))
        for i in range(self.lives):
            x = W - 36 - i * 30
            pg.draw.polygon(surf, CYAN, [(x, 22), (x + 10, 44), (x, 38), (x - 10, 44)], 2)
        y = H - 40
        for k, v in self.power.items():
            if v > 0:
                col, name = PICKUPS[k]
                surf.blit(font(24).render(name, True, col), (24, y))
                pg.draw.rect(surf, col, (110, y + 6, v * 14, 6))
                y -= 26
        if self.banner > 0:
            t = font(90).render(f"WAVE {self.wave}", True, WHITE)
            t.set_alpha(int(255 * min(1, self.banner)))
            surf.blit(t, t.get_rect(center=(W / 2, H / 2 - 120)))


def selftest():
    """Headless bot that aims at the nearest enemy; checks the game survives many waves without crashing."""
    random.seed(1)
    g = Game(Sfx())
    g.state = "play"
    for frame in range(20000):
        target = min(g.enemies, key=lambda e: e.pos.distance_to(g.pos)).pos if g.enemies else V(W / 2, 0)
        move = V(math.cos(frame / 50), math.sin(frame / 70))
        g.update(1 / 60, move, target, True, frame % 90 == 0)
        if g.state == "over":
            assert g.lives == 0 and g.hi >= g.score
            g.reset()
            g.state = "play"
    assert g.wave >= 3 or g.hi > 0, (g.wave, g.hi)
    print(f"selftest ok: wave {g.wave}, score {g.score}, best {g.hi}")


def main():
    if "--selftest" in sys.argv:
        global SAVE
        SAVE = os.path.join(os.environ.get("TEMP", "."), "voidlight_selftest_hi")
        os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
        pg.init()
        pg.display.set_mode((1, 1))
        return selftest()
    pg.init()
    screen = pg.display.set_mode((W, H), pg.SCALED | pg.RESIZABLE)
    pg.display.set_caption("VOIDLIGHT")
    fonts = {}
    font = lambda sz: fonts.setdefault(sz, pg.font.Font(None, sz))
    canvas, clock = pg.Surface((W, H)), pg.time.Clock()
    g = Game(Sfx())
    while True:
        dt = min(clock.tick(144) / 1000, 1 / 30)
        dash = click = False
        for ev in pg.event.get():
            if ev.type == pg.QUIT:
                return
            if ev.type == pg.KEYDOWN:
                if ev.key == pg.K_F11:
                    pg.display.toggle_fullscreen()
                elif ev.key in (pg.K_ESCAPE, pg.K_p):
                    if g.state == "menu" and ev.key == pg.K_ESCAPE:
                        return
                    g.state = {"play": "paused", "paused": "play"}.get(g.state, g.state)
                elif ev.key == pg.K_SPACE:
                    dash = True
                elif ev.key == pg.K_RETURN:
                    click = True
            if ev.type == pg.MOUSEBUTTONDOWN:
                dash, click = dash or ev.button == 3, click or ev.button == 1
        if g.state in ("menu", "over") and click:
            g.reset()
            g.state = "play"
        elif g.state == "play":
            k = pg.key.get_pressed()
            move = V((k[pg.K_d] or k[pg.K_RIGHT]) - (k[pg.K_a] or k[pg.K_LEFT]),
                     (k[pg.K_s] or k[pg.K_DOWN]) - (k[pg.K_w] or k[pg.K_UP]))
            g.update(dt, move, pg.mouse.get_pos(), pg.mouse.get_pressed()[0], dash)

        g.draw(canvas, font)
        if g.state == "menu":
            for i, (txt, sz, col, y) in enumerate((
                    ("VOIDLIGHT", 150, CYAN, 220), ("survive the endless waves", 36, (180, 180, 220), 300),
                    ("WASD move   MOUSE aim   LEFT CLICK shoot   SPACE / RIGHT CLICK dash", 30, (140, 140, 180), 430),
                    ("chain kills fast for up to x8 score   grab T R S power-ups", 30, (140, 140, 180), 465),
                    ("P pause   F11 fullscreen   ESC quit", 30, (140, 140, 180), 500),
                    ("CLICK TO START", 44, WHITE if pg.time.get_ticks() // 500 % 2 else (120, 120, 140), 590),
                    (f"BEST  {g.hi:,}", 32, (255, 230, 70), 640))):
                t = font(sz).render(txt, True, col)
                canvas.blit(t, t.get_rect(center=(W / 2, y)))
        # cheap bloom: blur by downscale/upscale, then add on top
        glow = pg.transform.smoothscale(pg.transform.smoothscale(canvas, (W // 6, H // 6)), (W, H))
        off = (random.uniform(-g.shake, g.shake), random.uniform(-g.shake, g.shake))
        screen.fill((0, 0, 0))
        screen.blit(canvas, off)
        screen.blit(glow, off, special_flags=pg.BLEND_ADD)
        if g.state != "menu":
            g.hud(screen, font)
        if g.state in ("paused", "over"):
            shade = pg.Surface((W, H), pg.SRCALPHA)
            shade.fill((0, 0, 0, 150))
            screen.blit(shade, (0, 0))
            lines = [("PAUSED", 110, WHITE), ("press P to resume", 34, (180, 180, 220))] if g.state == "paused" else [
                ("GAME OVER", 120, (255, 60, 140)), (f"score {g.score:,}   wave {g.wave}", 44, WHITE),
                ("NEW BEST!" if g.new_hi else f"best {g.hi:,}", 40, (255, 230, 70)), ("click to retry", 34, (180, 180, 220))]
            for i, (txt, sz, col) in enumerate(lines):
                t = font(sz).render(txt, True, col)
                screen.blit(t, t.get_rect(center=(W / 2, H / 2 - 80 + i * 70)))
        pg.display.flip()


if __name__ == "__main__":
    main()
