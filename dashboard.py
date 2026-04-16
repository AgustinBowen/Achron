"""
dashboard.py
Dashboard gráfico estilo F1 para el AChron.
En PC: abre una ventana pygame del tamaño de la pantalla real.
En Raspberry Pi + TFT: mismo código, distinto destino de salida.

Uso:
    python dashboard.py sesion.gpx
    python dashboard.py sesion.gpx --speed 2
"""

import sys
import json
import time
import argparse
import threading
import gpxpy
import pygame

from lap_timer import LapTimer, fmt_time


# ── Config ──────────────────────────────────────────────────────────────────────
CONFIG_FILE = "dashboard.json"
# ────────────────────────────────────────────────────────────────────────────────


def load_config():
    with open(CONFIG_FILE) as f:
        return json.load(f)


def c(cfg, key):
    """Devuelve un color del config como tupla RGB."""
    return tuple(cfg["colores"][key])


class Dashboard:
    def __init__(self, cfg):
        self.cfg = cfg
        self.ancho = cfg["pantalla"]["ancho"]
        self.alto = cfg["pantalla"]["alto"]
        self.margen = cfg["layout"]["margen"]

        pygame.init()
        pygame.display.set_caption("AChron — " + cfg["pista"]["nombre"])
        self.screen = pygame.display.set_mode((self.ancho, self.alto))
        self.clock = pygame.time.Clock()

        # Fuentes — usa la monospace del sistema
        self._init_fonts()

    def _init_fonts(self):
        f = self.cfg["fuentes"]
        mono = pygame.font.match_font("dejavusansmono,ubuntumono,couriernew,monospace")
        self.font_huge   = pygame.font.Font(mono, f["tiempo_actual"])
        self.font_stat   = pygame.font.Font(mono, f["stat"])
        self.font_delta  = pygame.font.Font(mono, f["delta"])
        self.font_vel    = pygame.font.Font(mono, f["velocidad"])
        self.font_label  = pygame.font.Font(mono, f["label"])
        self.font_lap    = pygame.font.Font(mono, f["lap"])

    def draw(self, state):
        cfg = self.cfg
        m = self.margen
        W = self.ancho
        screen = self.screen

        screen.fill(tuple(cfg["pantalla"]["fondo"]))

        y = m

        # ── Fila superior: LAP ────────────────────────────────────────────────
        label = self.font_lap.render("LAP", True, c(cfg, "label"))
        screen.blit(label, (m, y))

        laps_total = len([l for l in state.laps if not l.is_outlap])
        lap_str = str(state.lap_number)
        val = self.font_lap.render(lap_str, True, (255, 255, 255))
        screen.blit(val, (W - m - val.get_width(), y))

        y += 20
        pygame.draw.line(screen, (26, 26, 26), (m, y), (W - m, y), 1)
        y += 12

        # ── Label "vuelta actual" ─────────────────────────────────────────────
        lbl = self.font_label.render("VUELTA ACTUAL", True, c(cfg, "label"))
        screen.blit(lbl, (m, y))
        y += 16

        # ── Tiempo actual (número grande) ─────────────────────────────────────
        tiempo_str = fmt_time(state.current_lap_time)
        t_surf = self.font_huge.render(tiempo_str, True, c(cfg, "tiempo_actual"))
        screen.blit(t_surf, ((W - t_surf.get_width()) // 2, y))
        y += t_surf.get_height() + cfg["layout"]["gap"]

        # ── Fila: MEJOR + ÚLTIMO ──────────────────────────────────────────────
        box_w = (W - 2 * m - 8) // 2
        box_h = 52

        self._draw_stat_box(screen, m, y, box_w, box_h,
                            "MEJOR", fmt_time(state.best_lap_time), "mejor")
        self._draw_stat_box(screen, m + box_w + 8, y, box_w, box_h,
                            "ÚLTIMO", fmt_time(state.last_lap_time), "ultimo")
        y += box_h + cfg["layout"]["gap"]

        # ── Delta ─────────────────────────────────────────────────────────────
        delta_box_h = 60
        pygame.draw.rect(screen, c(cfg, "fondo_caja"),
                         (m, y, W - 2 * m, delta_box_h), border_radius=6)
        pygame.draw.rect(screen, c(cfg, "borde_caja"),
                         (m, y, W - 2 * m, delta_box_h), 1, border_radius=6)

        lbl = self.font_label.render("DELTA VS MEJOR", True, c(cfg, "label"))
        screen.blit(lbl, (m + 10, y + 8))

        if (state.last_lap_time is not None and
                state.best_lap_time is not None and
                not state.last_lap_is_outlap and
                state.lap_number > 1):
            delta_val = state.last_lap_time - state.best_lap_time
            sign = "+" if delta_val >= 0 else "-"
            delta_str = f"{sign}{abs(delta_val):.3f}"
            color_key = "delta_positivo" if delta_val >= 0 else "delta_negativo"
        else:
            delta_str = "--.---"
            color_key = "label"

        d_surf = self.font_delta.render(delta_str, True, c(cfg, color_key))
        screen.blit(d_surf, (m + 10, y + 22))
        y += delta_box_h + cfg["layout"]["gap"]

        # ── Separador ─────────────────────────────────────────────────────────
        pygame.draw.line(screen, (17, 17, 17), (m, y), (W - m, y), 1)
        y += 10

        # ── Velocidad ─────────────────────────────────────────────────────────
        lbl = self.font_label.render("VELOCIDAD", True, c(cfg, "label"))
        screen.blit(lbl, (m, y))

        vel_str = f"{state.speed_kmh:.0f}"
        v_surf = self.font_vel.render(vel_str, True, c(cfg, "velocidad"))
        kmh = self.font_label.render("km/h", True, c(cfg, "label"))
        screen.blit(v_surf, (W - m - kmh.get_width() - 6 - v_surf.get_width(), y))
        screen.blit(kmh, (W - m - kmh.get_width(), y + v_surf.get_height() - kmh.get_height()))
        y += v_surf.get_height() + 6

        # Barra de velocidad
        vel_max = cfg["pista"]["velocidad_max"]
        pct = min(state.speed_kmh / vel_max, 1.0)
        bar_w = W - 2 * m
        bar_h = 6
        pygame.draw.rect(screen, (17, 17, 17), (m, y, bar_w, bar_h), border_radius=3)
        if pct > 0:
            pygame.draw.rect(screen, c(cfg, "velocidad"),
                             (m, y, int(bar_w * pct), bar_h), border_radius=3)
        y += bar_h + cfg["layout"]["gap"]

        # ── Sectores ──────────────────────────────────────────────────────────
        lbl = self.font_label.render("SECTORES", True, c(cfg, "label"))
        screen.blit(lbl, (m, y))
        y += 16

        n_sectores = cfg["pista"]["sectores"]
        sec_gap = 4
        sec_w = (W - 2 * m - sec_gap * (n_sectores - 1)) // n_sectores
        sec_h = 6

        # Calcular sector actual basado en progreso de vuelta
        # (simplificado: divide el tiempo de vuelta en sectores iguales)
        if state.best_lap_time and state.current_lap_time > 0:
            progreso = min(state.current_lap_time / state.best_lap_time, 1.0)
            sector_actual = int(progreso * n_sectores)
        else:
            sector_actual = -1

        for i in range(n_sectores):
            sx = m + i * (sec_w + sec_gap)
            if i < sector_actual:
                color = c(cfg, "sector_similar")
            elif i == sector_actual:
                color = c(cfg, "sector_mejor")
            else:
                color = c(cfg, "sector_vacio")
            pygame.draw.rect(screen, color, (sx, y, sec_w, sec_h), border_radius=3)

        pygame.display.flip()

    def _draw_stat_box(self, screen, x, y, w, h, label_str, value_str, color_key):
        cfg = self.cfg
        pygame.draw.rect(screen, c(cfg, "fondo_caja"), (x, y, w, h), border_radius=6)
        pygame.draw.rect(screen, c(cfg, "borde_caja"), (x, y, w, h), 1, border_radius=6)
        lbl = self.font_label.render(label_str, True, c(cfg, "label"))
        screen.blit(lbl, (x + 8, y + 7))
        val = self.font_stat.render(value_str, True, c(cfg, color_key))
        screen.blit(val, (x + 8, y + 22))

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return False
        return True

    def quit(self):
        pygame.quit()


def run(gpx_file: str, speed: float = 3.0):
    cfg = load_config()

    try:
        with open(gpx_file) as f:
            gpx = gpxpy.parse(f)
    except FileNotFoundError:
        print(f"✗ No se encontró '{gpx_file}'")
        sys.exit(1)

    points = []
    for track in gpx.tracks:
        for seg in track.segments:
            for pt in seg.points:
                if pt.time is not None:
                    points.append((pt.latitude, pt.longitude, pt.time.timestamp()))

    if not points:
        print("✗ El GPX no tiene puntos con timestamp")
        sys.exit(1)

    finish_lat = cfg["pista"]["finish_lat"]
    finish_lon = cfg["pista"]["finish_lon"]

    timer = LapTimer()
    timer.set_finish_line(finish_lat, finish_lon)
    timer._lap_start_time = points[0][2]

    dash = Dashboard(cfg)

    prev_gpx_time = points[0][2]
    prev_real_time = None

    for lat, lon, gpx_ts in points:
        if not dash.handle_events():
            break

        if prev_real_time is not None:
            gpx_dt = gpx_ts - prev_gpx_time
            wait = gpx_dt / speed
            if 0 < wait < 2.0:
                time.sleep(wait)

        prev_real_time = time.time()
        prev_gpx_time = gpx_ts

        state = timer.update(lat, lon, gpx_ts)
        dash.draw(state)
        dash.clock.tick(60)

    # Pantalla final con resumen
    time.sleep(3)
    dash.quit()
    timer.save_session("sesion_albertella_resultados.csv")
    print(f"\nMejor vuelta: {fmt_time(timer.state.best_lap_time)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("gpx_file", nargs="?", default="session.gpx")
    parser.add_argument("--speed", type=float, default=3.0)
    args = parser.parse_args()
    run(args.gpx_file, args.speed)