"""
Earth and Space Race - Orchestrateur principal (R2D2Engine2D - Game Off 2026).
"""

import math
import os
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "R2D2Engine2D" / "build"))
sys.path.insert(0, str(ROOT_DIR / "game"))

import _r2d2
from ai import AIDriverSystem, build_track_flow_field
from ecs import Sprite, Transform, World
from load_assets import ASSETS_DIR, AssetManager
from menu import GameMenu
from player import PlayerSystem
from race_rules import compute_race_standings, step_physics_and_collisions
from renderer import GameRenderer
from ui import RaceHUD


class EarthAndSpaceRace:
    # Remplacez "race_new1.json" par le nom exact de votre nouvelle map dans game/assets/
    TRACK_LIST = ("race_earth1.json", "race_space1.json", "race_new1.json")
    LAPS_PER_TRACK = 3

    def __init__(self):
        self.win = _r2d2.Window(900, 750, "Earth and Space Race - R2D2Engine2D")
        self.gfx = GameRenderer(900, 750)
        self.assets = AssetManager()
        self.car_textures = self.assets.load_car_textures()
        self.menu = GameMenu(num_tracks=len(self.TRACK_LIST))
        self.hud = RaceHUD()
        self.player = PlayerSystem(self.win, self.is_road)

        self.world = World()
        self.track = None
        self.ai_system = None
        self.car_idx, self.kart_scale, self.ai_count = 0, 0.42, 7
        self.track_idx = 0
        self.stage_num = 1
        self.total_laps_completed = 0
        self.state, self.loading_frames, self.countdown_timer, self.esc_cd = "MENU", 0, 0.0, 0.0

        self.fps_timer, self.fps_frames, self.current_fps = 0.0, 0, 0
        self.last_cpu_time, self.cpu_cores = time.process_time(), os.cpu_count() or 1
        self.current_cpu_pct, self.current_ram_mb = 0, self._read_ram_mb()

    def _read_ram_mb(self) -> int:
        try:
            with open("/proc/self/status", "r") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1]) // 1024
        except OSError:
            pass
        return 0

    def is_wall(self, x: float, y: float, angle: float = 0.0, radius_scale: float = 1.0) -> bool:
        half_w = self.kart_scale * 0.26 * radius_scale
        half_l = self.kart_scale * 0.36 * radius_scale

        fwd_x, fwd_y = -math.sin(angle), -math.cos(angle)
        right_x, right_y = math.cos(angle), -math.sin(angle)

        offsets = (
            (fwd_x * half_l - right_x * half_w, fwd_y * half_l - right_y * half_w),
            (fwd_x * half_l + right_x * half_w, fwd_y * half_l + right_y * half_w),
            (-right_x * half_w, -right_y * half_w),
            (right_x * half_w, right_y * half_w),
            (-fwd_x * half_l - right_x * half_w, -fwd_y * half_l - right_y * half_w),
            (-fwd_x * half_l + right_x * half_w, -fwd_y * half_l + right_y * half_w),
        )

        w, h = self.track.width, self.track.height
        wall_gids = self.track.wall_gids
        layers = self.track.layers

        for ox, oy in offsets:
            gx, gy = int(x + ox), int(y + oy)
            if gx < 0 or gy < 0 or gx >= w or gy >= h:
                return True
            idx = gy * w + gx
            for layer in layers:
                if idx < len(layer) and layer[idx] in wall_gids:
                    return True
        return False

    def _has_gid(self, x: float, y: float, gid_set: set) -> bool:
        gx, gy = int(x), int(y)
        if not gid_set or gx < 0 or gy < 0 or gx >= self.track.width or gy >= self.track.height:
            return False
        idx = gy * self.track.width + gx
        return any(idx < len(layer) and layer[idx] in gid_set for layer in self.track.layers)

    def is_road(self, x: float, y: float) -> bool:
        return self._has_gid(x, y, self.track.road_gids)

    def is_finish(self, x: float, y: float) -> bool:
        return self._has_gid(x, y, self.track.finish_gids)

    def _stop_ai(self):
        if self.ai_system is not None:
            self.ai_system.shutdown()
            self.ai_system = None

    def load_track(self):
        self._stop_ai()
        chosen = None
        for offset in range(len(self.TRACK_LIST)):
            idx = (self.track_idx + offset) % len(self.TRACK_LIST)
            candidate = self.TRACK_LIST[idx]
            if (ASSETS_DIR / candidate).is_file():
                chosen = candidate
                self.track_idx = idx
                break

        if not chosen:
            raise FileNotFoundError(f"Aucun circuit trouvé dans {ASSETS_DIR}")

        self.track = self.assets.load_track(chosen)
        self.progress_map, ordered = build_track_flow_field(
            self.track.width, self.track.height, self.is_road, self.is_wall, self.is_finish
        )
        self.total_track_cells = max(1, len(ordered))
        self.road_cells_list = ordered
        self.finish_cells = {(gx, gy) for gx, gy in ordered if self.is_finish(gx + 0.5, gy + 0.5)}

        self.world = World()
        self.lap, self.player_lap_pct, self.player_rank, self.gap_pct, self.live_standings = 1, 0, 1, 0.0, []

        p_gx, p_gy = ordered[(len(ordered) - 1) % len(ordered)]
        line_gx, line_gy = ordered[0]
        start_angle = math.atan2(-(line_gx - p_gx), -(line_gy - p_gy))

        self.player_eid = self.player.spawn(
            self.world, p_gx + 0.5, p_gy + 0.5, start_angle, self.car_textures[self.car_idx], 5.0, 2.0, 1.0
        )
        self.ai_system = AIDriverSystem(self.is_wall, self.is_road, self.progress_map, ordered)
        self.ai_system.spawn_opponents(self.world, ordered, self.car_textures, self.car_idx, 5.0, 2.0, 1.0, self.ai_count)
        for _, (spr,) in self.world.query(Sprite):
            spr.scale_mul = self.kart_scale

        self.ai_system.start_adaptive_loop(self.world, max_hz=100.0, min_hz=10.0)
        self.countdown_timer = 2.4

    def update(self, dt: float):
        self.car_idx = self.player.update(self.world, dt, self.car_textures, self.car_idx)
        step_physics_and_collisions(
            self.world, dt, self.lap, self.kart_scale, self.player_eid, self.player, self.is_wall, self.is_road
        )
        self.lap, self.player_lap_pct, self.player_rank, self.gap_pct, self.live_standings = compute_race_standings(
            self.world, self.progress_map, self.total_track_cells,
            self.player_eid, self.player, self.is_finish, self.lap
        )

        # Changement automatique de circuit tous les 3 tours
        if self.lap > self.LAPS_PER_TRACK:
            self._stop_ai()
            self.total_laps_completed += self.LAPS_PER_TRACK
            self.stage_num += 1
            self.track_idx = (self.track_idx + 1) % len(self.TRACK_LIST)
            self.state, self.loading_frames = "LOADING", 2
            return

        if self.player.hp <= 0.0:
            self._stop_ai()
            self.state = "GAMEOVER"

    def render(self):
        self.gfx.begin_frame()
        draw = self.gfx.draw

        if self.state == "MENU":
            self.menu.render(draw, self.car_textures)
        elif self.state == "LOADING":
            self.menu._draw_box(draw, 0.0, 0.0, 1.25, 0.42, (0.04, 0.06, 0.10, 0.92), (0.0, 0.85, 1.0, 1.0), 0.006)
            self.menu._draw_label(draw, 0.0, 0.09, f"CIRCUIT #{self.track_idx + 1} - ETAPE {self.stage_num}", 0.052, (0.0, 0.9, 1.0, 1.0))
            self.menu._draw_label(draw, 0.0, -0.05, f"Generation de {self.ai_count} pilotes IA", 0.036, (0.85, 0.9, 1.0, 1.0))
        else:
            p_tr = self.world.get(self.player_eid, Transform)
            cam = (p_tr.x, p_tr.y, p_tr.angle) if p_tr else (1.5, 1.5, 0.0)
            self.gfx.render_world(self.track, self.world, *cam)
            self.hud.render(
                draw, self.player.hp, self.lap, self.LAPS_PER_TRACK, self.stage_num,
                self.player_rank, len(self.live_standings), self.player_lap_pct, self.gap_pct
            )
            karts_pos = [("", tr.x, tr.y, eid == self.player_eid) for eid, (tr,) in self.world.query(Transform)]
            self.hud.render_minimap_and_board(draw, self.track.width, self.track.height, self.road_cells_list, self.finish_cells, karts_pos, self.live_standings)

            if self.state == "RACE" and self.countdown_timer > 0.0:
                step = min(3, int(self.countdown_timer / 0.8) + 1)
                col = (1.0, 0.25, 0.25, 1.0) if step >= 2 else (1.0, 0.85, 0.1, 1.0)
                self.menu._draw_box(draw, 0.0, 0.12, 0.26, 0.22, (0.04, 0.06, 0.10, 0.88), col, 0.006)
                self.menu._draw_label(draw, 0.0, 0.12, str(step), 0.11, col)

            if self.state == "GAMEOVER":
                total_laps = self.total_laps_completed + (self.lap - 1)
                self.menu._draw_box(draw, 0.0, 0.04, 1.24, 0.58, (0.04, 0.05, 0.09, 0.94), (1.0, 0.25, 0.30, 1.0), 0.007)
                self.menu._draw_label(draw, 0.0, 0.21, "KART DETRUIT !", 0.068, (1.0, 0.25, 0.30, 1.0))
                self.menu._draw_label(draw, 0.0, 0.07, f"Circuits : {self.stage_num} | Tours : {total_laps} ({self.player_lap_pct}%)", 0.032, (0.95, 0.95, 1.0, 1.0))
                self.menu._draw_label(draw, 0.0, -0.06, "ENTREE / ESPACE : Rejouer", 0.036, (0.2, 1.0, 0.45, 1.0))
                self.menu._draw_label(draw, 0.0, -0.16, "ECHAP : Retour au Menu", 0.032, (0.75, 0.82, 0.92, 1.0))

        fps_col = (0.2, 1.0, 0.4, 1.0) if self.current_fps >= 55 else (1.0, 0.75, 0.2, 1.0)
        self.menu._draw_box(draw, -0.82, -0.92, 0.30, 0.075, (0.04, 0.06, 0.10, 0.85), fps_col, 0.004)
        self.menu._draw_label(draw, -0.82, -0.92, f"FPS: {self.current_fps}", 0.032, fps_col)
        self.menu._draw_box(draw, -0.36, -0.92, 0.56, 0.075, (0.04, 0.06, 0.10, 0.85), (0.0, 0.85, 1.0, 1.0), 0.004)
        self.menu._draw_label(draw, -0.36, -0.92, f"CPU:{self.current_cpu_pct}% RAM:{self.current_ram_mb}Mo", 0.028, (0.0, 0.85, 1.0, 1.0))
        self.gfx.end_frame()

    def run(self):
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
                    self.current_cpu_pct = int(round(((now_cpu - self.last_cpu_time) / self.fps_timer) * 100.0 / self.cpu_cores))
                    self.last_cpu_time = now_cpu
                    self.current_ram_mb = self._read_ram_mb()
                    self.fps_timer, self.fps_frames = 0.0, 0

                self.esc_cd = max(0.0, self.esc_cd - dt)

                if self.state == "MENU":
                    if self.win.is_key_pressed(256) and self.esc_cd <= 0.0:
                        break
                    action = self.menu.update(self.win, dt, len(self.car_textures))
                    if action == "START":
                        self.car_idx = self.menu.car_idx
                        self.kart_scale = self.menu.kart_scale
                        self.ai_count = self.menu.ai_count
                        self.track_idx = self.menu.track_idx
                        self.stage_num = 1
                        self.total_laps_completed = 0
                        self.state, self.loading_frames = "LOADING", 2
                    elif action == "QUIT":
                        break
                elif self.state == "LOADING":
                    self.loading_frames -= 1
                    if self.loading_frames <= 0:
                        self.load_track()
                        self.update(0.001)
                        self.state = "RACE"
                        last = time.perf_counter()
                elif self.state == "GAMEOVER":
                    if self.win.is_key_pressed(256) and self.esc_cd <= 0.0:
                        self._stop_ai()
                        self.state, self.esc_cd = "MENU", 0.25
                    elif self.win.is_key_pressed(257) or self.win.is_key_pressed(32):
                        self.stage_num = 1
                        self.total_laps_completed = 0
                        self.state, self.loading_frames = "LOADING", 2
                else:
                    if self.win.is_key_pressed(256) and self.esc_cd <= 0.0:
                        self._stop_ai()
                        self.state, self.esc_cd = "MENU", 0.25
                        continue
                    if self.countdown_timer > 0.0:
                        self.countdown_timer = max(0.0, self.countdown_timer - dt)
                    else:
                        self.update(dt)

                self.render()
        finally:
            self._stop_ai()
            self.menu.cleanup()
            self.hud.cleanup()
            self.assets.cleanup()
            self.gfx.shutdown()


if __name__ == "__main__":
    EarthAndSpaceRace().run()
