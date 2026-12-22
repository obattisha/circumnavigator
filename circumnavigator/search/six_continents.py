"""Schedule search for six continents routes."""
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
    max_legs: int = 7,
    budget_hours: float = 80.0,
    max_wait_hours: int = 24,
    top_n: int = 50,
    verbose: bool = True,
    team: bool = False,
    buffer_minutes: int = 0,
) -> list[ScheduledRoute]:
    """Return the fastest schedule per distinct airport sequence, ranked by elapsed time."""
    return optimize(origins, freq_map, airports, start_dates, max_legs,
                    budget_hours, max_wait_hours, top_n, verbose,
                    "mixed", False, team=team,
                    buffer_minutes=buffer_minutes)
