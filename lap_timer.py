"""
lap_timer.py
Motor del cronómetro: detección de vuelta, outlap, cálculo de delta, historial de sesión.
Sin dependencias de hardware — funciona igual en PC que en Raspberry Pi.
"""

import time
import math
import csv
from dataclasses import dataclass, field
from typing import Optional


def haversine(lat1, lon1, lat2, lon2) -> float:
    """Distancia en metros entre dos coordenadas GPS."""
    R = 6371000
    φ1, φ2 = math.radians(lat1), math.radians(lat2)
    dφ = math.radians(lat2 - lat1)
    dλ = math.radians(lon2 - lon1)
    a = math.sin(dφ/2)**2 + math.cos(φ1) * math.cos(φ2) * math.sin(dλ/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def fmt_time(seconds: Optional[float]) -> str:
    """Formatea segundos como M:SS.mmm"""
    if seconds is None:
        return "--:--.---"
    m = int(seconds // 60)
    s = seconds % 60
    return f"{m}:{s:06.3f}"


def fmt_delta(delta: Optional[float]) -> str:
    """Formatea delta como +X.XXX o -X.XXX"""
    if delta is None:
        return "  --.---"
    sign = "+" if delta >= 0 else "-"
    return f"{sign}{abs(delta):.3f}"


@dataclass
class LapRecord:
    number: int
    time: float
    is_outlap: bool = False
    delta_to_best: Optional[float] = None


@dataclass
class SessionState:
    """Estado completo de la sesión en un momento dado."""
    lap_number: int = 0
    current_lap_time: float = 0.0
    last_lap_time: Optional[float] = None
    last_lap_is_outlap: bool = False
    best_lap_time: Optional[float] = None
    delta: Optional[float] = None
    speed_kmh: float = 0.0
    laps: list = field(default_factory=list)
    finish_lat: Optional[float] = None
    finish_lon: Optional[float] = None


class LapTimer:
    """
    Motor de cronometraje para karting.

    Uso:
        timer = LapTimer()
        timer.set_finish_line(lat, lon)
        state = timer.update(lat, lon, timestamp)
    """

    FINISH_THRESHOLD_M = 10     # metros para detectar cruce de meta
    MIN_LAP_TIME_S = 15         # mínimo entre detecciones (evita doble conteo)


    def __init__(self):
        self.state = SessionState()
        self._lap_start_time: Optional[float] = None
        self._prev_lat: Optional[float] = None
        self._prev_lon: Optional[float] = None
        self._prev_time: Optional[float] = None
        self._finish_set = False

    def set_finish_line(self, lat: float, lon: float):
        self.state.finish_lat = lat
        self.state.finish_lon = lon
        self._lap_start_time = None
        self._finish_set = True

    def _is_outlap(self, lap_time: float) -> bool:
        """La primera vuelta siempre es outlap (salida desde boxes)."""
        return self.state.lap_number == 1

    def update(self, lat: float, lon: float, timestamp: float) -> SessionState:
        """Procesa un nuevo punto GPS y devuelve el estado actualizado."""

        if not self._finish_set:
            self.set_finish_line(lat, lon)
            self._lap_start_time = timestamp
            self._prev_lat, self._prev_lon, self._prev_time = lat, lon, timestamp
            return self.state

        # Velocidad instantánea
        if self._prev_time is not None and timestamp > self._prev_time:
            dist = haversine(self._prev_lat, self._prev_lon, lat, lon)
            dt = timestamp - self._prev_time
            self.state.speed_kmh = (dist / dt) * 3.6

        # Tiempo de vuelta actual
        if self._lap_start_time is not None:
            self.state.current_lap_time = timestamp - self._lap_start_time

        # Detectar cruce de meta
        dist_to_finish = haversine(lat, lon, self.state.finish_lat, self.state.finish_lon)

        if (dist_to_finish < self.FINISH_THRESHOLD_M and
                self.state.current_lap_time > self.MIN_LAP_TIME_S):
            self._register_lap(timestamp)

        self._prev_lat, self._prev_lon, self._prev_time = lat, lon, timestamp
        return self.state

    def _register_lap(self, timestamp: float):
        """Registra una vuelta completada."""
        lap_time = self.state.current_lap_time
        self.state.lap_number += 1
        self.state.last_lap_time = lap_time

        is_outlap = self._is_outlap(lap_time)
        self.state.last_lap_is_outlap = is_outlap

        # Solo actualizar mejor vuelta si no es outlap
        if not is_outlap:
            if self.state.best_lap_time is None or lap_time < self.state.best_lap_time:
                self.state.best_lap_time = lap_time

        # Delta (solo para vueltas válidas)
        if not is_outlap and self.state.best_lap_time is not None:
            self.state.delta = lap_time - self.state.best_lap_time
        else:
            self.state.delta = None

        record = LapRecord(
            number=self.state.lap_number,
            time=lap_time,
            is_outlap=is_outlap,
            delta_to_best=self.state.delta
        )
        self.state.laps.append(record)

        # Reset para nueva vuelta
        self._lap_start_time = timestamp

    def save_session(self, filename: str = "sesion_resultados.csv"):
        """Guarda los resultados en CSV, separando outlaps de vueltas válidas."""
        valid_laps = [l for l in self.state.laps if not l.is_outlap]

        with open(filename, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Vuelta", "Tiempo", "Tiempo (seg)", "Delta vs mejor", "Tipo"])
            for lap in self.state.laps:
                tipo = "OUTLAP" if lap.is_outlap else "vuelta"
                delta_str = f"{lap.delta_to_best:.3f}" if lap.delta_to_best is not None else "—"
                writer.writerow([
                    lap.number,
                    fmt_time(lap.time),
                    f"{lap.time:.3f}",
                    delta_str,
                    tipo,
                ])

            # Resumen al pie del CSV
            writer.writerow([])
            writer.writerow(["RESUMEN"])
            writer.writerow(["Vueltas válidas", len(valid_laps)])
            if valid_laps:
                best = min(l.time for l in valid_laps)
                avg = sum(l.time for l in valid_laps) / len(valid_laps)
                worst = max(l.time for l in valid_laps)
                writer.writerow(["Mejor vuelta", fmt_time(best)])
                writer.writerow(["Promedio", fmt_time(avg)])
                writer.writerow(["Peor vuelta", fmt_time(worst)])

        print(f"\n✓ Sesión guardada en {filename}")