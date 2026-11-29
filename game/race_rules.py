"""
Physique des karts, survie/élimination des IA, collisions O(N) bornées et classement en direct.
"""

import math
from ecs import AIDriver, KartPhysics, RaceProgress, Transform, World


def step_physics_and_collisions(
    world: World, dt: float, lap: int, kart_scale: float,
    player_eid: int, player_sys, is_wall_fn, is_road_fn
):
    speed_mult = 1.0 + (lap - 1) * 0.10
    grid = {}
    ai_drivers = {eid: ai for eid, (ai,) in world.query(AIDriver)}
    dead_ais = []

    def damage_ai(eid: int, amount: float, invuln: float = 0.35):
        ai = ai_drivers.get(eid)
        if ai and ai.invuln_timer <= 0.0:
            ai.hp = max(0.0, ai.hp - amount)
            ai.invuln_timer = invuln

    for eid, (tr, phys) in world.query(Transform, KartPhysics):
        dir_x = -math.sin(tr.angle)
        dir_y = -math.cos(tr.angle)
        eff_speed = phys.speed * speed_mult

        nx = tr.x + dir_x * eff_speed * dt
        if not is_wall_fn(nx, tr.y, tr.angle):
            tr.x = nx
        else:
            if eid == player_eid and abs(eff_speed) > 2.0:
                player_sys.take_damage(abs(eff_speed) * 2.2, 0.35)
            elif abs(eff_speed) > 2.0:
                damage_ai(eid, abs(eff_speed) * 2.5, 0.35)
            phys.speed *= 0.45

        ny = tr.y + dir_y * eff_speed * dt
        if not is_wall_fn(tr.x, ny, tr.angle):
            tr.y = ny
        else:
            if eid == player_eid and abs(eff_speed) > 2.0:
                player_sys.take_damage(abs(eff_speed) * 2.2, 0.35)
            elif abs(eff_speed) > 2.0:
                damage_ai(eid, abs(eff_speed) * 2.5, 0.35)
            phys.speed *= 0.45

        # Survie des IA : régénération sur route à pleine vitesse, usure si bloquées
        ai = ai_drivers.get(eid)
        if ai:
            ai.invuln_timer = max(0.0, ai.invuln_timer - dt)
            if abs(eff_speed) < 0.6:
                ai.hp -= 12.0 * dt
            elif is_road_fn(tr.x, tr.y) and eff_speed > 3.5:
                ai.hp = min(100.0, ai.hp + 3.0 * dt)
            if ai.hp <= 0.0:
                dead_ais.append(eid)
                continue

        cell = (int(tr.x), int(tr.y))
        bucket = grid.get(cell)
        if bucket is None:
            grid[cell] = [(eid, tr, phys)]
        elif len(bucket) < 6 or eid == player_eid:
            bucket.append((eid, tr, phys))

    min_dist = kart_scale * 0.56
    min_dist_sq = min_dist * min_dist

    for (gx, gy), cell_karts in grid.items():
        neighbors = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                nb = grid.get((gx + dx, gy + dy))
                if nb:
                    neighbors.extend(nb[:4])

        for e1, t1, p1 in cell_karts:
            for e2, t2, p2 in neighbors:
                if e1 >= e2:
                    continue
                dx, dy = t2.x - t1.x, t2.y - t1.y
                d_sq = dx * dx + dy * dy
                if 0.00001 < d_sq < min_dist_sq:
                    d = math.sqrt(d_sq)
                    impact = abs(p1.speed - p2.speed) * speed_mult
                    if impact > 1.5:
                        if e1 == player_eid or e2 == player_eid:
                            player_sys.take_damage(impact * 2.5, 0.4)
                        if e1 in ai_drivers:
                            damage_ai(e1, impact * 2.5, 0.4)
                        if e2 in ai_drivers:
                            damage_ai(e2, impact * 2.5, 0.4)

                    push = (min_dist - d) * 0.5
                    px, py = (dx / d) * push, (dy / d) * push
                    if not is_wall_fn(t1.x - px, t1.y - py, t1.angle):
                        t1.x -= px
                        t1.y -= py
                    if not is_wall_fn(t2.x + px, t2.y + py, t2.angle):
                        t2.x += px
                        t2.y += py

    for dead_eid in dead_ais:
        world.destroy_entity(dead_eid)


def compute_race_standings(
    world: World, progress_map: dict, total_cells: int,
    player_eid: int, player_sys, is_finish_fn, current_lap: int
):
    karts_status = []
    lap = current_lap
    player_lap_pct = 0

    for eid, (tr, prog) in world.query(Transform, RaceProgress):
        cell_prog = progress_map.get((int(tr.x), int(tr.y)), prog.last_cell_prog)
        prog.last_cell_prog = cell_prog
        ratio = cell_prog / total_cells
        prog.lap_pct = int(round(ratio * 100.0))

        if 0.25 <= ratio <= 0.50:
            prog.cp1 = True
        elif prog.cp1 and 0.55 <= ratio <= 0.85:
            prog.cp2 = True
        elif prog.cp1 and prog.cp2 and is_finish_fn(tr.x, tr.y):
            prog.lap += 1
            prog.cp1 = False
            prog.cp2 = False
            if eid == player_eid:
                lap = prog.lap
                player_sys.heal(15.0)
                print(f"[TOUR {lap}] Vitesse x{1.0 + (lap - 1) * 0.10:.2f} | Vie : {int(player_sys.hp)}%")

        prog.total_progress = float(prog.lap - 1) + ratio
        if eid == player_eid:
            player_lap_pct = prog.lap_pct

        karts_status.append((prog.total_progress, ratio, eid, eid == player_eid))

    karts_status.sort(reverse=True)

    player_rank = 1
    gap_pct = 0.0
    rival_progress = 0.0
    for rank_zero, (tot_prog, _, _, is_p) in enumerate(karts_status):
        if is_p:
            player_rank = rank_zero + 1
            gap_pct = 0.0 if player_rank == 1 else max(0.0, (rival_progress - tot_prog) * 100.0)
            break
        rival_progress = tot_prog

    return lap, player_lap_pct, player_rank, gap_pct, karts_status
