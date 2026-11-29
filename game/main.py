#!/usr/bin/env python3
"""
Earth and Space Race - Orchestrateur principal (R2D2Engine2D - Game Off 2026).
Assemble : ecs.py, load_assets.py, player.py, ai.py, ui.py, menu.py.
"""

import math
import os
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "R2D2Engine2D" / "build"))
sys.path.insert(0, str(ROOT_DIR / "game"))

import _r2d2
from ai import AIDriverSystem, build_track_flow_field
from ecs import KartPhysics, RaceProgress, Sprite, Transform, World
from load_assets import ASSETS_DIR, AssetManager
from menu import GameMenu
from player import PlayerSystem
from ui import RaceHUD

VS = """#version 140
in vec3 p; in vec2 uv;
uniform vec2 u_pos, u_scale;
uniform float u_angle;
out vec2 v_uv;
void main(){
    float c = cos(u_angle), s = sin(u_angle);
    vec2 rot = vec2(p.x * c - p.y * s, p.x * s + p.y * c);
    gl_Position = vec4(rot * u_scale + u_pos, 0.0, 1.0);
    v_uv = uv;
}"""

FS = """#version 140
in vec2 v_uv; out vec4 c; uniform sampler2D u_tex; uniform vec4 u_col;
void main(){ vec4 t = texture(u_tex, v_uv); if(t.a < 0.1) discard; c = t * u_col; }"""


class EarthAndSpaceRace:
    def __init__(self):
        self.win = _r2d2.Window(900, 750, "Earth and Space Race - R2D2Engine2D")
        self.ren = _r2d2.RendererGL3()
        self.ren.init(900, 750)

        with tempfile.NamedTemporaryFile("w", delete=False) as fv, tempfile.NamedTemporaryFile("w", delete=False) as ff:
            fv.write(VS)
            ff.write(FS)
            vp, fp = fv.name, ff.name
        self.sh = _r2d2.ShaderGL3()
        self.sh.load(vp, fp)
        os.unlink(vp)
        os.unlink(fp)

        self.quad = _r2d2.MeshGL3()
        self.quad.upload_quad(1.0, 1.0)

        self.assets = AssetManager()
        self.car_textures = self.assets.load_car_textures()
        self.car_idx = 0

        # Détecte automatiquement toutes les maps Tiled (.json) dans assets/
        discovered = sorted(p.name for p in ASSETS_DIR.glob("*.json") if p.is_file())
        self.track_list = discovered if discovered else ["race_earth1.json", "race_space1.json"]

        self.menu = GameMenu()
        self.hud = RaceHUD()
        self.player = PlayerSystem(self.win, self.is_road)
        self.world = World()
        self.track = None
        self.current_track_name = None
        self.ai_system = None
        self.loading_frames = 0
        self.kart_scale = 0.42
        self.ai_count = 7
        self.scale_cd = 0.0
        self.esc_cd = 0.0
        self.state = "MENU"
        self.fps_timer = 0.0
        self.fps_frames = 0
        self.current_fps = 0
        self.quad = _r2d2.MeshGL3()
        self.quad.upload_quad(1.0, 1.0)
        self._last_tex = None
        self.last_cpu_time = time.process_time()
        self.cpu_cores = os.cpu_count() or 1
        self.current_cpu_pct = 0
        self.current_ram_mb = self._read_ram_mb()

    def is_wall(self, x: float, y: float) -> bool:
        r = self.kart_scale * 0.55
        for cx, cy in ((x - r, y - r), (x + r, y - r), (x - r, y + r), (x + r, y + r)):
            gx, gy = int(cx), int(cy)
            if gx < 0 or gy < 0 or gx >= self.track.width or gy >= self.track.height:
                return True
            idx = gy * self.track.width + gx
            for layer in self.track.layers:
                if idx < len(layer) and layer[idx] in self.track.wall_gids:
                    return True
        return False

    def _has_gid(self, x: float, y: float, gid_set: set) -> bool:
        if not gid_set:
            return False
        gx, gy = int(x), int(y)
        if gx < 0 or gy < 0 or gx >= self.track.width or gy >= self.track.height:
            return False
        idx = gy * self.track.width + gx
        return any(idx < len(layer) and layer[idx] in gid_set for layer in self.track.layers)

    def is_road(self, x: float, y: float) -> bool:
        return self._has_gid(x, y, self.track.road_gids)

    def is_finish(self, x: float, y: float) -> bool:
        return self._has_gid(x, y, self.track.finish_gids)

    def load_track(self, forced_name: str | None = None):
        if self.ai_system is not None:
            self.ai_system.shutdown()
            self.ai_system = None

        if forced_name and (ASSETS_DIR / forced_name).is_file():
            chosen_name = forced_name
        else:
            candidates = [t for t in self.track_list if (ASSETS_DIR / t).is_file()]
            if not candidates:
                raise FileNotFoundError(f"Aucun circuit trouvé dans {ASSETS_DIR}")
            # Évite de retomber deux fois de suite sur la même map si plusieurs existent
            if len(candidates) > 1 and self.current_track_name in candidates:
                pool = [t for t in candidates if t != self.current_track_name]
                chosen_name = random.choice(pool)
            else:
                chosen_name = random.choice(candidates)

        self.current_track_name = chosen_name
        self.track = self.assets.load_track(chosen_name)
        self.progress_map, ordered_cells = build_track_flow_field(
            self.track.width, self.track.height, self.is_road, self.is_wall, self.is_finish
        )
        self.total_track_cells = max(1, len(ordered_cells))
        self.road_cells_list = ordered_cells
        self.finish_cells = {(gx, gy) for gx, gy in ordered_cells if self.is_finish(gx + 0.5, gy + 0.5)}

        self.world = World()
        self.lap = 1
        self.player_lap_pct = 0
        self.player_rank = 1
        self.gap_pct = 0.0
        self.live_standings = []

        n_cells = len(ordered_cells)
        pole_idx = (n_cells - 1) % n_cells
        p_gx, p_gy = ordered_cells[pole_idx]
        line_gx, line_gy = ordered_cells[0]
        start_angle = math.atan2(-(line_gx - p_gx), -(line_gy - p_gy))

        base_road_spd, base_grass_spd, base_accel = 5.0, 2.0, 1.0

        self.player_eid = self.player.spawn(
            self.world, p_gx + 0.5, p_gy + 0.5, start_angle,
            self.car_textures[self.car_idx], base_road_spd, base_grass_spd, base_accel
        )

        self.ai_system = AIDriverSystem(self.is_wall, self.is_road, self.progress_map, ordered_cells)
        self.ai_system.spawn_opponents(
            self.world, ordered_cells, self.car_textures, self.car_idx, base_road_spd, base_grass_spd, base_accel,
            count=self.ai_count
        )

        for _, (spr,) in self.world.query(Sprite):
            spr.scale_mul = self.kart_scale

        print(f"[CIRCUIT] {chosen_name} ({self.total_track_cells} tuiles) | Tour 1 | Taille : {int(self.kart_scale * 100)}%")

    def draw(self, tex, x, y, sx, sy, angle=0.0, col=(1.0, 1.0, 1.0, 1.0)):
        if tex is not self._last_tex:
            tex.bind(0)
            self._last_tex = tex
        self.sh.set_vec2("u_pos", x, y)
        self.sh.set_vec2("u_scale", sx, sy)
        self.sh.set_vec4("u_col", *col)
        self.sh.set_float("u_angle", angle)
        self.quad.draw()

    def system_physics_and_collisions(self, dt: float):
        speed_mult = 1.0 + (self.lap - 1) * 0.10
        grid = {}

        for eid, (tr, phys) in self.world.query(Transform, KartPhysics):
            dir_x = -math.sin(tr.angle)
            dir_y = -math.cos(tr.angle)
            eff_speed = phys.speed * speed_mult

            nx = tr.x + dir_x * eff_speed * dt
            if not self.is_wall(nx, tr.y):
                tr.x = nx
            else:
                if eid == self.player_eid and abs(eff_speed) > 2.0:
                    self.player.take_damage(abs(eff_speed) * 2.2, 0.35)
                phys.speed *= 0.45

            ny = tr.y + dir_y * eff_speed * dt
            if not self.is_wall(tr.x, ny):
                tr.y = ny
            else:
                if eid == self.player_eid and abs(eff_speed) > 2.0:
                    self.player.take_damage(abs(eff_speed) * 2.2, 0.35)
                phys.speed *= 0.45

            # Insertion directe dans la grille spatiale pour la passe de collision
            grid.setdefault((int(tr.x), int(tr.y)), []).append((eid, tr, phys))

        min_dist = self.kart_scale * 0.72
        min_dist_sq = min_dist * min_dist

        for (gx, gy), cell_karts in grid.items():
            neighbors = []
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nb = grid.get((gx + dx, gy + dy))
                    if nb:
                        neighbors.extend(nb)

            for e1, t1, p1 in cell_karts:
                for e2, t2, p2 in neighbors:
                    if e1 >= e2:
                        continue
                    dx, dy = t2.x - t1.x, t2.y - t1.y
                    d_sq = dx * dx + dy * dy
                    if 0.00001 < d_sq < min_dist_sq:
                        d = math.sqrt(d_sq)
                        if e1 == self.player_eid or e2 == self.player_eid:
                            impact = abs(p1.speed - p2.speed) * speed_mult
                            if impact > 1.5:
                                self.player.take_damage(impact * 2.5, 0.4)
                        push = (min_dist - d) * 0.5
                        px, py = (dx / d) * push, (dy / d) * push
                        if not self.is_wall(t1.x - px, t1.y - py):
                            t1.x -= px
                            t1.y -= py
                        if not self.is_wall(t2.x + px, t2.y + py):
                            t2.x += px
                            t2.y += py

    def update(self, dt: float):
        # Réglage à la volée de la taille des karts en course (touches K / L)
        self.scale_cd = max(0.0, self.scale_cd - dt)
        if self.scale_cd <= 0.0:
            if self.win.is_key_pressed(75):  # K
                self.kart_scale = max(0.24, round(self.kart_scale - 0.04, 2))
                for _, (spr,) in self.world.query(Sprite):
                    spr.scale_mul = self.kart_scale
                self.scale_cd = 0.15
            elif self.win.is_key_pressed(76):  # L
                self.kart_scale = min(0.76, round(self.kart_scale + 0.04, 2))
                for _, (spr,) in self.world.query(Sprite):
                    spr.scale_mul = self.kart_scale
                self.scale_cd = 0.15

        self.car_idx = self.player.update(self.world, dt, self.car_textures, self.car_idx)
        self.ai_system.update(self.world, dt)
        self.system_physics_and_collisions(dt)

        karts_status = []
        for eid, (tr, prog_comp) in self.world.query(Transform, RaceProgress):
            cell = (int(tr.x), int(tr.y))
            cell_prog = self.progress_map.get(cell, prog_comp.last_cell_prog)
            prog_comp.last_cell_prog = cell_prog

            ratio = cell_prog / self.total_track_cells
            prog_comp.lap_pct = int(round(ratio * 100.0))

            if 0.25 <= ratio <= 0.50:
                prog_comp.cp1 = True
            elif prog_comp.cp1 and 0.55 <= ratio <= 0.85:
                prog_comp.cp2 = True
            elif prog_comp.cp1 and prog_comp.cp2 and self.is_finish(tr.x, tr.y):
                prog_comp.lap += 1
                prog_comp.cp1 = False
                prog_comp.cp2 = False
                if eid == self.player_eid:
                    self.lap = prog_comp.lap
                    self.player.heal(15.0)
                    print(f"[TOUR {self.lap}] Vitesse x{1.0 + (self.lap - 1) * 0.10:.2f} | Vie : {int(self.player.hp)}%")

            prog_comp.total_progress = float(prog_comp.lap - 1) + ratio
            if eid == self.player_eid:
                self.player_lap_pct = prog_comp.lap_pct

            karts_status.append((prog_comp.total_progress, ratio, eid, eid == self.player_eid))

        karts_status.sort(reverse=True)
        self.live_standings = karts_status

        rival_progress = 0.0
        for rank_zero, (tot_prog, _, eid, is_p) in enumerate(karts_status):
            if is_p:
                self.player_rank = rank_zero + 1
                self.gap_pct = 0.0 if self.player_rank == 1 else max(0.0, (rival_progress - tot_prog) * 100.0)
                break
            rival_progress = tot_prog

        if self.player.hp <= 0.0:
            print(f"\n[KART DÉTRUIT] Tours complétés : {self.lap - 1} ({self.player_lap_pct}% du tour {self.lap})")
            self.load_track()
    def _read_ram_mb(self) -> int:
        try:
            with open("/proc/self/status", "r") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1]) // 1024
        except OSError:
            pass
        return 0

    def render(self):
        self.ren.begin_frame(0.03, 0.04, 0.06, 1.0)
        self._last_tex = None
        self.sh.use()
        self.sh.set_int("u_tex", 0)

        if self.state == "MENU":
            self.menu.render(self.draw, self.car_textures)
            fps_col = (0.2, 1.0, 0.4, 1.0) if self.current_fps >= 55 else (1.0, 0.75, 0.2, 1.0)
            self.menu._draw_box(self.draw, -0.82, -0.92, 0.30, 0.075, (0.04, 0.06, 0.10, 0.85), fps_col, 0.004)
            self.menu._draw_label(self.draw, -0.82, -0.92, f"FPS: {self.current_fps}", 0.032, fps_col)

            sys_col = (0.0, 0.85, 1.0, 1.0)
            self.menu._draw_box(self.draw, -0.36, -0.92, 0.56, 0.075, (0.04, 0.06, 0.10, 0.85), sys_col, 0.004)
            self.menu._draw_label(self.draw, -0.36, -0.92, f"CPU:{self.current_cpu_pct}% RAM:{self.current_ram_mb}Mo",0.028, sys_col)
            self.ren.end_frame()
            return

        if self.state == "LOADING":
            self.menu._draw_box(self.draw, 0.0, 0.0, 1.15, 0.36, (0.04, 0.06, 0.10, 0.92), (0.0, 0.85, 1.0, 1.0), 0.006)
            self.menu._draw_label(self.draw, 0.0, 0.06, "CHARGEMENT DU CIRCUIT...", 0.052, (0.0, 0.9, 1.0, 1.0))
            self.menu._draw_label(self.draw, 0.0, -0.06, f"Generation de {self.ai_count} pilotes IA", 0.036, (0.85, 0.9, 1.0, 1.0))
            self.ren.end_frame()
            return

        zoom_y = 0.3
        zoom_x = zoom_y * (750.0 / 900.0)
        aspect = 900.0 / 750.0

        p_tr = self.world.get(self.player_eid, Transform)
        cam_x = p_tr.x if p_tr else 1.5
        cam_y = p_tr.y if p_tr else 1.5
        cam_angle = p_tr.angle if p_tr else 0.0

        player_screen_y = -0.32
        cos_c = math.cos(-cam_angle)
        sin_c = math.sin(-cam_angle)

        def world_to_camera(wx: float, wy: float) -> tuple[float, float]:
            dx = (wx - cam_x) * zoom_y
            dy = -(wy - cam_y) * zoom_y
            rx = dx * cos_c - dy * sin_c
            ry = dx * sin_c + dy * cos_c
            return rx / aspect, ry + player_screen_y

        view_radius = int(2.2 / zoom_y) + 2
        min_gx = max(0, int(cam_x) - view_radius)
        max_gx = min(self.track.width, int(cam_x) + view_radius + 1)
        min_gy = max(0, int(cam_y) - view_radius)
        max_gy = min(self.track.height, int(cam_y) + view_radius + 1)

        for layer in self.track.layers:
            for gy in range(min_gy, max_gy):
                row_off = gy * self.track.width
                for gx in range(min_gx, max_gx):
                    gid = layer[row_off + gx]
                    tex = self.track.gid_textures.get(gid)
                    if not tex:
                        continue
                    sx, sy = world_to_camera(gx + 0.5, gy + 0.5)
                    if abs(sx) <= 1.35 and abs(sy) <= 1.35:
                        self.draw(tex, sx, sy, zoom_x, zoom_y, angle=-cam_angle)

        for eid, (tr, spr) in self.world.query(Transform, Sprite):
            sx, sy = world_to_camera(tr.x, tr.y)
            if abs(sx) <= 1.35 and abs(sy) <= 1.35:
                rel_angle = (tr.angle - cam_angle) + spr.angle_offset
                self.draw(spr.texture, sx, sy, zoom_x * spr.scale_mul, zoom_y * spr.scale_mul, angle=rel_angle)

        self.hud.render(
            self.draw,
            self.player.hp,
            self.lap,
            self.player_rank,
            len(self.live_standings),
            self.player_lap_pct,
            self.gap_pct,
        )

        karts_pos = [("", tr.x, tr.y, eid == self.player_eid) for eid, (tr,) in self.world.query(Transform)]
        self.hud.render_minimap_and_board(
            self.draw, self.track.width, self.track.height, self.road_cells_list, self.finish_cells, karts_pos, self.live_standings
        )

        fps_col = (0.2, 1.0, 0.4, 1.0) if self.current_fps >= 55 else (1.0, 0.75, 0.2, 1.0)
        self.menu._draw_box(self.draw, -0.82, -0.92, 0.30, 0.075, (0.04, 0.06, 0.10, 0.85), fps_col, 0.004)
        self.menu._draw_label(self.draw, -0.82, -0.92, f"FPS: {self.current_fps}", 0.032, fps_col)
        self.ren.end_frame()

    def run(self):
        print("=== EARTH AND SPACE RACE ===")
        last = time.perf_counter()
        try:
            while not self.win.should_close():
                self.win.poll_events()
                now = time.perf_counter()
                raw_dt = now - last
                dt, last = min(raw_dt, 0.05), now

                self.fps_timer += raw_dt
                self.fps_frames += 1
                if self.fps_timer >= 0.25:
                    self.current_fps = int(round(self.fps_frames / self.fps_timer))
                    now_cpu = time.process_time()
                    # Pourcentage normalisé sur l'ensemble des cœurs de votre machine (0 à 100%)
                    self.current_cpu_pct = int(
                        round(((now_cpu - self.last_cpu_time) / self.fps_timer) * 100.0 / self.cpu_cores))
                    self.last_cpu_time = now_cpu
                    self.current_ram_mb = self._read_ram_mb()
                    self.fps_timer = 0.0
                    self.fps_frames = 0

                self.esc_cd = max(0.0, self.esc_cd - dt)

                if self.state == "MENU":
                    if self.win.is_key_pressed(256) and self.esc_cd <= 0.0:
                        break
                    action = self.menu.update(self.win, dt, len(self.car_textures))
                    if action == "START":
                        self.car_idx = self.menu.car_idx
                        self.kart_scale = self.menu.kart_scale
                        self.ai_count = self.menu.ai_count
                        self.load_track()
                        self.state = "RACE"
                    elif action == "QUIT":
                        break
                else:
                    if self.win.is_key_pressed(256) and self.esc_cd <= 0.0:
                        self.state = "MENU"
                        self.esc_cd = 0.25
                        continue
                    self.update(dt)

                self.render()
        finally:
            if self.ai_system is not None:
                self.ai_system.shutdown()
            self.menu.cleanup()
            self.hud.cleanup()
            self.assets.cleanup()
            del self.quad, self.sh
            self.ren.shutdown()


if __name__ == "__main__":
    EarthAndSpaceRace().run()
