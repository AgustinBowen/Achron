"""
generate_track.py
Genera un archivo GPX simulando una sesión de karting completa.
Pista sintética basada en un circuito tipo karting con recta, chicanes y curvas.
Ejecutar: python generate_track.py
"""

import gpxpy
import gpxpy.gpx
import math
import random
from datetime import datetime, timedelta

# ── Pista: serie de (lat, lon) que forman el circuito ──────────────────────────
# Basado en coordenadas relativas, centradas en un punto ficticio
BASE_LAT = -43.3000
BASE_LON = -65.1000

def offset(lat, lon, dx_m, dy_m):
    """Desplaza un punto lat/lon en metros."""
    dlat = dy_m / 111320
    dlon = dx_m / (111320 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon

# Waypoints del circuito (en metros desde el origen)
# Circuito tipo karting: ~600m por vuelta
TRACK_POINTS_M = [
    (0,    0),      # 0 - línea de largada/llegada
    (80,   0),      # 1 - recta principal
    (160,  0),      # 2
    (220,  20),     # 3 - entrada curva 1
    (260,  60),     # 4
    (260,  120),    # 5 - curva 1 (derecha)
    (240,  160),    # 6
    (200,  180),    # 7
    (150,  180),    # 8 - chicane
    (110,  160),    # 9
    (80,   140),    # 10
    (60,   110),    # 11
    (60,   80),     # 12 - curva 2 (izquierda)
    (80,   50),     # 13
    (80,   20),     # 14
    (40,   10),     # 15 - curva lenta
    (10,   10),     # 16
    (0,    0),      # 17 - cierra el circuito
]

def build_track():
    """Genera los waypoints en lat/lon."""
    return [offset(BASE_LAT, BASE_LON, x, y) for x, y in TRACK_POINTS_M]

def interpolate(p1, p2, steps):
    """Interpola puntos entre dos coordenadas."""
    pts = []
    for i in range(steps):
        t = i / steps
        lat = p1[0] + (p2[0] - p1[0]) * t
        lon = p1[1] + (p2[1] - p1[1]) * t
        pts.append((lat, lon))
    return pts

def simulate_session(laps=6, hz=10):
    """
    Simula una sesión completa de karting.
    hz: frecuencia de muestreo del GPS (10 = 10 puntos por segundo)
    """
    track = build_track()
    
    # Velocidad promedio ~60 km/h en karting amateur → ~16.7 m/s
    # Vuelta de ~600m → ~36 segundos por vuelta
    # Con variación entre vueltas para simular realismo
    base_lap_time = 36.0  # segundos

    all_points = []
    
    for lap in range(laps):
        # Variación realista de tiempo por vuelta
        variation = random.gauss(0, 0.8)  # ±0.8 seg de variación
        lap_time = base_lap_time + variation + (1.5 if lap == 0 else 0)  # lap 0 más lento
        
        # Construir los puntos de esta vuelta interpolados
        lap_points = []
        for i in range(len(track) - 1):
            segment_len = math.dist(
                [track[i][0] * 111320, track[i][1] * 111320],
                [track[i+1][0] * 111320, track[i+1][1] * 111320]
            )
            total_len = sum(
                math.dist(
                    [track[j][0] * 111320, track[j][1] * 111320],
                    [track[j+1][0] * 111320, track[j+1][1] * 111320]
                )
                for j in range(len(track)-1)
            )
            steps = max(2, int((segment_len / total_len) * lap_time * hz))
            lap_points.extend(interpolate(track[i], track[i+1], steps))
        
        all_points.append((lap_points, lap_time))
    
    return all_points

def generate_gpx(output_file="session.gpx"):
    gpx = gpxpy.gpx.GPX()
    track = gpxpy.gpx.GPXTrack()
    gpx.tracks.append(track)
    segment = gpxpy.gpx.GPXTrackSegment()
    track.segments.append(segment)

    session_data = simulate_session(laps=6)
    start_time = datetime.utcnow()
    t = start_time

    for lap_num, (points, lap_time) in enumerate(session_data):
        dt = timedelta(seconds=lap_time / len(points))
        for lat, lon in points:
            # Agregar pequeño ruido GPS realista (±1-2m)
            noise_lat = random.gauss(0, 0.000008)
            noise_lon = random.gauss(0, 0.000008)
            pt = gpxpy.gpx.GPXTrackPoint(
                latitude=lat + noise_lat,
                longitude=lon + noise_lon,
                time=t
            )
            segment.points.append(pt)
            t += dt

    with open(output_file, "w") as f:
        f.write(gpx.to_xml())
    
    print(f"✓ Sesión generada: {output_file}")
    print(f"  {len(session_data)} vueltas, {sum(len(p) for p,_ in session_data)} puntos GPS")
    print(f"  Vueltas: {[f'{t:.3f}s' for _,t in session_data]}")

if __name__ == "__main__":
    generate_gpx()
