"""
simulator.py
Reproduce un archivo GPX como si fuera el GPS real, mostrando el display en terminal.

Uso:
    python simulator.py sesion.gpx                         # pista por defecto (Albertella)
    python simulator.py sesion.gpx --pista otra_pista      # otra pista guardada
    python simulator.py sesion.gpx --meta -43.299 -65.272  # coordenadas manuales
    python simulator.py sesion.gpx --speed 5               # velocidad de reproducción
"""

import sys
import time
import argparse
import gpxpy
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.columns import Columns
from rich.text import Text
from rich import box

from lap_timer import LapTimer, fmt_time, fmt_delta


# ── Pistas guardadas ────────────────────────────────────────────────────────────
# Agregá acá cualquier pista nueva. Formato: "nombre": (lat, lon)
PISTAS = {
    "albertella": (-43.29980496599703, -65.2724555365982),
    # "otra_pista": (-34.123, -58.456),
}

PISTA_DEFAULT = "albertella"
# ───────────────────────────────────────────────────────────────────────────────


console = Console()


def parse_args():
    parser = argparse.ArgumentParser(description="Simulador de data logger para karting")
    parser.add_argument("gpx_file", nargs="?", default="session.gpx")
    parser.add_argument("--speed", type=float, default=3.0,
                        help="Multiplicador de velocidad (default: 3x)")
    parser.add_argument("--pista", type=str, default=PISTA_DEFAULT,
                        help=f"Pista guardada: {list(PISTAS.keys())}")
    parser.add_argument("--meta", type=float, nargs=2, metavar=("LAT", "LON"),
                        help="Coordenadas manuales de meta")
    return parser.parse_args()


def get_finish_line(args) -> tuple[float, float]:
    if args.meta:
        lat, lon = args.meta
        console.print(f"[dim]Meta: coordenadas manuales ({lat}, {lon})[/]")
        return lat, lon
    if args.pista in PISTAS:
        lat, lon = PISTAS[args.pista]
        console.print(f"[dim]Meta: {args.pista} ({lat:.5f}, {lon:.5f})[/]")
        return lat, lon
    console.print(f"[yellow]⚠ Pista '{args.pista}' no encontrada, usando '{PISTA_DEFAULT}'[/]")
    return PISTAS[PISTA_DEFAULT]


def build_display(state, lap_completed=False) -> Panel:
    """Display principal — simula la pantalla física."""

    main = Table.grid(padding=(0, 2))
    main.add_column(justify="right", min_width=14)
    main.add_column(justify="left", min_width=14)

    main.add_row(
        Text("LAP", style="dim"),
        Text(str(state.lap_number) if state.lap_number else "—", style="bold white")
    )
    main.add_row(
        Text("ACTUAL", style="dim"),
        Text(fmt_time(state.current_lap_time), style="bold cyan")
    )
    main.add_row(Text(""), Text(""))

    # Último tiempo — si fue outlap lo indica
    if state.last_lap_is_outlap and state.last_lap_time is not None:
        last_text = Text(f"{fmt_time(state.last_lap_time)}  OUTLAP", style="dim")
    else:
        last_text = Text(fmt_time(state.last_lap_time), style="white")

    main.add_row(Text("ÚLTIMO", style="dim"), last_text)
    main.add_row(
        Text("MEJOR", style="dim"),
        Text(fmt_time(state.best_lap_time), style="bold green")
    )

    # Delta — solo para vueltas válidas
    if (state.last_lap_time is not None and
            state.best_lap_time is not None and
            not state.last_lap_is_outlap and
            state.lap_number > 1):
        delta_val = state.last_lap_time - state.best_lap_time
        if delta_val <= 0:
            delta_text = Text(fmt_delta(delta_val), style="bold green")
        elif delta_val < 1.0:
            delta_text = Text(fmt_delta(delta_val), style="bold yellow")
        else:
            delta_text = Text(fmt_delta(delta_val), style="bold red")
    else:
        delta_text = Text("  --.---", style="dim")

    main.add_row(Text("DELTA", style="dim"), delta_text)
    main.add_row(Text(""), Text(""))
    main.add_row(
        Text("VEL", style="dim"),
        Text(f"{state.speed_kmh:.0f} km/h", style="bold yellow")
    )

    border_style = "bright_green" if lap_completed else "blue"
    title = "🏁  VUELTA COMPLETADA" if lap_completed else "●  ALBERTELLA"
    return Panel(main, title=title, border_style=border_style, padding=(1, 3))


def build_lap_history(state) -> Panel:
    """Historial de vueltas — outlaps en gris, vueltas válidas con delta."""
    table = Table(box=box.SIMPLE, show_header=True, header_style="bold dim")
    table.add_column("Vuelta", justify="center", width=7)
    table.add_column("Tiempo", justify="right", width=10)
    table.add_column("Delta", justify="right", width=10)

    for lap in reversed(state.laps[-8:]):
        if lap.is_outlap:
            table.add_row(
                Text(str(lap.number), style="dim"),
                Text(fmt_time(lap.time), style="dim"),
                Text("OUTLAP", style="dim"),
            )
            continue

        is_best = (state.best_lap_time is not None and
                   abs(lap.time - state.best_lap_time) < 0.001)
        time_style = "bold green" if is_best else "white"

        if is_best:
            delta_str = Text("  MEJOR", style="bold green")
        else:
            delta_val = lap.time - state.best_lap_time
            delta_str = Text(fmt_delta(delta_val),
                             style="yellow" if delta_val < 1.0 else "red")

        table.add_row(
            Text(str(lap.number), style="dim"),
            Text(fmt_time(lap.time), style=time_style),
            delta_str,
        )

    return Panel(table, title="Historial", border_style="dim", padding=(0, 1))


def run_simulator(gpx_file: str, finish_lat: float, finish_lon: float,
                  speed_multiplier: float = 3.0):

    try:
        with open(gpx_file) as f:
            gpx = gpxpy.parse(f)
    except FileNotFoundError:
        console.print(f"[red]✗ No se encontró '{gpx_file}'[/]")
        sys.exit(1)

    points = []
    for track in gpx.tracks:
        for segment in track.segments:
            for pt in segment.points:
                if pt.time is not None:
                    points.append((pt.latitude, pt.longitude, pt.time.timestamp()))

    if not points:
        console.print("[red]✗ El GPX no tiene puntos con timestamp[/]")
        sys.exit(1)

    console.print(f"\n[bold]AChron — Kartódromo Juan Albertella[/]")
    console.print(f"[dim]{gpx_file} · {len(points)} puntos GPS · {speed_multiplier}x[/]\n")
    time.sleep(1)

    timer = LapTimer()
    timer.set_finish_line(finish_lat, finish_lon)
    timer._lap_start_time = points[0][2]

    lap_completed_frames = 0

    with Live(console=console, refresh_per_second=20) as live:
        prev_real_time = None
        prev_gpx_time = points[0][2]

        for lat, lon, gpx_ts in points:
            if prev_real_time is not None:
                gpx_dt = gpx_ts - prev_gpx_time
                wait = gpx_dt / speed_multiplier
                if 0 < wait < 2.0:
                    time.sleep(wait)

            prev_real_time = time.time()
            prev_gpx_time = gpx_ts

            prev_laps = timer.state.lap_number
            state = timer.update(lat, lon, gpx_ts)

            if state.lap_number > prev_laps:
                lap_completed_frames = 20
            lap_completed_frames = max(0, lap_completed_frames - 1)

            live.update(Columns([
                build_display(state, lap_completed=lap_completed_frames > 0),
                build_lap_history(state)
            ]))

    # Resumen final
    valid_laps = [l for l in state.laps if not l.is_outlap]
    console.print()
    console.rule("[bold]Sesión finalizada[/]")
    console.print(f"  Vueltas válidas:  [bold]{len(valid_laps)}[/]")
    console.print(f"  Mejor vuelta:     [bold green]{fmt_time(state.best_lap_time)}[/]")
    if valid_laps:
        avg = sum(l.time for l in valid_laps) / len(valid_laps)
        worst = max(l.time for l in valid_laps)
        console.print(f"  Promedio:         {fmt_time(avg)}")
        console.print(f"  Peor vuelta:      {fmt_time(worst)}")
    console.print()

    timer.save_session("sesion_albertella_resultados.csv")


if __name__ == "__main__":
    args = parse_args()
    finish_lat, finish_lon = get_finish_line(args)
    run_simulator(args.gpx_file, finish_lat, finish_lon, args.speed)