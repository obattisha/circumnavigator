"""Schedule search for time space routes."""
from __future__ import annotations

from datetime import date

from circumnavigator.data.airports import Airport
from circumnavigator.phase2.airlabs_client import FlightFrequency
from circumnavigator.phase2.static_scheduler import ScheduledRoute
from .engine import optimize


def search(
    origins: list[str],
    freq_map: dict[tuple[str, str], list[FlightFrequency]],
    airports: dict[str, Airport],
    start_dates: list[date],
    max_legs: int = 4,
    direction: str = "eastbound",
    require_min_distance: bool = True,
    budget_hours: float = 89.0,    # prune anything over this — default 2× record
    max_wait_hours: int = 24,      # max connection wait at one airport
    top_n: int = 50,
    verbose: bool = True,
    buffer_minutes: int = 0,
) -> list[ScheduledRoute]:
    """Return the fastest schedule per distinct airport sequence, ranked by elapsed time."""
    return optimize(origins, freq_map, airports, start_dates, max_legs,
                    budget_hours, max_wait_hours, top_n, verbose,
                    direction, require_min_distance,
                    buffer_minutes=buffer_minutes)
