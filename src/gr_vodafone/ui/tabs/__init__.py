from dataclasses import dataclass


@dataclass
class Ctx:
    min_gestiones: int
    motive_colors: dict
    rate_ok: bool
    motive_filter: list
