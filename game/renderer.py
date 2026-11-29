"""
Gestionnaire de rendu OpenGL3 et batching de sprites pour R2D2Engine2D.
"""

from array import array
import math
import os
import tempfile
import _r2d2
from ecs import Sprite, Transform, AIDriver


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


class GameRenderer:
    def __init__(self, width: int = 900, height: int = 750):
        self.width = width
        self.height = height
        self.aspect = width / height
        self.inv_aspect = 1.0 / self.aspect
        self._white_tex = _r2d2.Texture()
        self._white_tex.load_from_memory([255, 255, 255, 255], 1, 1, True)
        self.ren = _r2d2.RendererGL3()
        self.ren.init(width, height)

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
        self._last_tex = None
        self._batch_meshes = []

    def begin_frame(self):
        self.ren.begin_frame(0.03, 0.04, 0.06, 1.0)
        self._last_tex = None
        self.sh.use()
        self.sh.set_int("u_tex", 0)

    def end_frame(self):
        self.ren.end_frame()

    def draw(self, tex, x: float, y: float, sx: float, sy: float, angle: float = 0.0, col=(1.0, 1.0, 1.0, 1.0)):
        if tex is not self._last_tex:
            tex.bind(0)
            self._last_tex = tex
        self.sh.set_vec2("u_pos", x, y)
        self.sh.set_vec2("u_scale", sx, sy)
        self.sh.set_vec4("u_col", *col)
        self.sh.set_float("u_angle", angle)
        self.quad.draw()

    @staticmethod
    def _append_quad(buf: array, sx: float, sy: float, half_size: float, cos_a: float, sin_a: float, inv_aspect: float):
        # Rotation dans l'espace carré PUIS projection sur X via inv_aspect
        rx0 = (-half_size * cos_a + half_size * sin_a) * inv_aspect + sx
        ry0 = (-half_size * sin_a - half_size * cos_a) + sy

        rx1 = ( half_size * cos_a + half_size * sin_a) * inv_aspect + sx
        ry1 = ( half_size * sin_a - half_size * cos_a) + sy

        rx2 = ( half_size * cos_a - half_size * sin_a) * inv_aspect + sx
        ry2 = ( half_size * sin_a + half_size * cos_a) + sy

        rx3 = (-half_size * cos_a - half_size * sin_a) * inv_aspect + sx
        ry3 = (-half_size * sin_a + half_size * cos_a) + sy

        buf.extend((
            rx0, ry0, 0.0, 0.0, 0.0,
            rx1, ry1, 0.0, 1.0, 0.0,
            rx2, ry2, 0.0, 1.0, 1.0,
            rx0, ry0, 0.0, 0.0, 0.0,
            rx2, ry2, 0.0, 1.0, 1.0,
            rx3, ry3, 0.0, 0.0, 1.0,
        ))

    def render_world(self, track, world, cam_x: float, cam_y: float, cam_angle: float):
        zoom_y = 0.42
        inv_asp = self.inv_aspect
        cos_c, sin_c = math.cos(-cam_angle), math.sin(-cam_angle)

        def to_screen(wx: float, wy: float) -> tuple[float, float]:
            dx, dy = (wx - cam_x) * zoom_y, -(wy - cam_y) * zoom_y
            return (dx * cos_c - dy * sin_c) * inv_asp, (dx * sin_c + dy * cos_c) - 0.32

        batch_tex = {}
        batch_buf = {}
        view_r = int(2.4 / zoom_y) + 2
        half_tile = zoom_y * 0.503

        for layer in track.layers:
            for gy in range(max(0, int(cam_y) - view_r), min(track.height, int(cam_y) + view_r + 1)):
                row_off = gy * track.width
                for gx in range(max(0, int(cam_x) - view_r), min(track.width, int(cam_x) + view_r + 1)):
                    tex = track.gid_textures.get(layer[row_off + gx])
                    if not tex:
                        continue
                    sx, sy = to_screen(gx + 0.5, gy + 0.5)
                    if abs(sx) <= 1.45 and abs(sy) <= 1.45:
                        tid = id(tex)
                        buf = batch_buf.get(tid)
                        if buf is None:
                            buf = array("f")
                            batch_tex[tid] = tex
                            batch_buf[tid] = buf
                        self._append_quad(buf, sx, sy, half_tile, cos_c, sin_c, inv_asp)

        for _, (tr, spr) in world.query(Transform, Sprite):
            if abs(tr.x - cam_x) > 7.0 or abs(tr.y - cam_y) > 7.0:
                continue
            sx, sy = to_screen(tr.x, tr.y)
            if abs(sx) <= 1.45 and abs(sy) <= 1.45:
                tex = spr.texture
                tid = id(tex)
                buf = batch_buf.get(tid)
                if buf is None:
                    buf = array("f")
                    batch_tex[tid] = tex
                    batch_buf[tid] = buf
                ang = (tr.angle - cam_angle) + spr.angle_offset
                self._append_quad(buf, sx, sy, zoom_y * spr.scale_mul * 0.5, math.cos(ang), math.sin(ang), inv_asp)

        self.sh.set_vec2("u_pos", 0.0, 0.0)
        self.sh.set_vec2("u_scale", 1.0, 1.0)
        self.sh.set_vec4("u_col", 1.0, 1.0, 1.0, 1.0)
        self.sh.set_float("u_angle", 0.0)

        for idx, (tid, buf) in enumerate(batch_buf.items()):
            while len(self._batch_meshes) <= idx:
                self._batch_meshes.append(_r2d2.MeshGL3())
            mesh = self._batch_meshes[idx]
            if mesh.upload_vertices(buf):
                tex = batch_tex.get(tid)
                tex.bind(0)
                self._last_tex = tex
                mesh.draw()
        zoom_x = zoom_y * inv_asp
        hp_bars = []
        for _, (tr, spr, ai) in world.query(Transform, Sprite, AIDriver):
            if ai.hp >= 99.0 or abs(tr.x - cam_x) > 7.0 or abs(tr.y - cam_y) > 7.0:
                continue
            sx, sy = to_screen(tr.x, tr.y)
            if abs(sx) <= 1.35 and abs(sy) <= 1.35:
                hp_bars.append((sx, sy + zoom_y * spr.scale_mul * 0.58, max(0.0, ai.hp / 100.0)))

        for bx, by, ratio in hp_bars[:30]:
            w_bar = zoom_x * 0.55
            h_bar = 0.014
            self.draw(self._white_tex, bx, by, w_bar, h_bar, 0.0, (0.05, 0.05, 0.08, 0.85))
            col = (0.2, 0.95, 0.35, 1.0) if ratio > 0.5 else ((1.0, 0.65, 0.1, 1.0) if ratio > 0.25 else (1.0, 0.2, 0.2, 1.0))
            fill_w = w_bar * ratio
            self.draw(self._white_tex, bx - (w_bar - fill_w) * 0.5, by, fill_w, h_bar * 0.75, 0.0, col)

    def shutdown(self):
        self._batch_meshes.clear()
        del self.quad, self.sh
        self.ren.shutdown()
