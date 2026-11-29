"""
Système de contrôle, santé et physique du joueur pour Earth and Space Race.
"""

import math
import _r2d2
from ecs import KartPhysics, PlayerControl, RaceProgress, Sprite, Transform, World


class PlayerSystem:
    def __init__(self, win: _r2d2.Window, is_road_fn):
        self.win = win
        self.is_road = is_road_fn
        self.eid = 0
        self.hp = 100.0
        self.hit_cd = 0.0
        self.car_switch_cd = 0.0

    def spawn(self, world: World, x: float, y: float, angle: float, texture, base_spd: float, grass_spd: float, accel: float) -> int:
        self.hp = 100.0
        self.hit_cd = 0.0
        self.eid = world.create_entity(
            Transform(x, y, angle),
            KartPhysics(max_road_speed=base_spd, max_grass_speed=grass_spd, accel_rate=accel),
            Sprite(texture),
            PlayerControl(),
            RaceProgress(),
        )
        return self.eid

    def take_damage(self, amount: float, cooldown: float = 0.35):
        if self.hit_cd <= 0.0:
            self.hp = max(0.0, self.hp - amount)
            self.hit_cd = cooldown

    def heal(self, amount: float):
        self.hp = min(100.0, self.hp + amount)

    def update(self, world: World, dt: float, car_textures: list, car_idx: int) -> int:
        self.hit_cd = max(0.0, self.hit_cd - dt)
        self.car_switch_cd = max(0.0, self.car_switch_cd - dt)

        # Changement de véhicule en direct avec la touche C
        if len(car_textures) > 1 and self.win.is_key_pressed(67) and self.car_switch_cd <= 0.0:
            car_idx = (car_idx + 1) % len(car_textures)
            spr = world.get(self.eid, Sprite)
            if spr:
                spr.texture = car_textures[car_idx]
            self.car_switch_cd = 0.25

        turn_left = (
            self.win.is_key_pressed(_r2d2.KEY_Q)
            or self.win.is_key_pressed(_r2d2.KEY_A)
            or self.win.is_key_pressed(_r2d2.KEY_LEFT)
            or self.win.is_key_pressed(_r2d2.KEY_S)
        )
        turn_right = self.win.is_key_pressed(_r2d2.KEY_D) or self.win.is_key_pressed(_r2d2.KEY_RIGHT)
        accel = self.win.is_key_pressed(_r2d2.KEY_Z) or self.win.is_key_pressed(_r2d2.KEY_W) or self.win.is_key_pressed(_r2d2.KEY_UP)
        brake = self.win.is_key_pressed(_r2d2.KEY_DOWN)

        turn_speed = math.radians(180.0)

        for _, (tr, phys, _) in world.query(Transform, KartPhysics, PlayerControl):
            if turn_left:
                tr.angle += turn_speed * dt
            if turn_right:
                tr.angle -= turn_speed * dt

            on_road = self.is_road(tr.x, tr.y)
            max_spd = phys.max_road_speed if on_road else phys.max_grass_speed

            if accel:
                rate = phys.accel_rate if on_road else 3.2
                phys.speed += (max_spd - phys.speed) * min(1.0, rate * dt)
            elif brake:
                if phys.speed > 0.1:
                    phys.speed = max(0.0, phys.speed - 9.5 * dt)
                else:
                    rev_max = -max_spd * 0.42
                    phys.speed += (rev_max - phys.speed) * min(1.0, 2.2 * dt)
            else:
                phys.speed *= math.exp(-1.8 * dt)
                if abs(phys.speed) < 0.03:
                    phys.speed = 0.0

            # Anti-camping (surchauffe à l'arrêt) + régénération native en roulant vite sur la piste
            if abs(phys.speed) < 1.2:
                self.hp = max(0.0, self.hp - 10.0 * dt)
            elif abs(phys.speed) >= 2.8 and self.hit_cd <= 0.0 and on_road:
                self.heal(6.0 * dt)

        return car_idx
