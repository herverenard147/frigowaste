"""Plans where to move lots that can still be saved."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Room:
    name: str
    free_kg: float


@dataclass(frozen=True)
class Move:
    product: str
    kg: float
    destination: str            # a room name, or "VENTE IMMEDIATE"


SELL = "VENTE IMMEDIATE"


def load_rooms(path):
    import json
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    rooms = []
    for name, v in raw.items():
        if name.startswith("_"):
            continue
        free = float(v["free_kg"])
        if free < 0:
            raise ValueError(f"room {name!r}: free_kg must be >= 0")
        rooms.append(Room(name, free))
    return rooms


def plan(statuses, price_by_product, rooms):
    """Greedy plan: lots with the highest value per kg get the free space first.

    Only WARN lots are moved (LOSS lots are lost). What does not fit is to be
    sold at once. Free space is consumed in the order the rooms are given.
    """
    lots = sorted((s for s in statuses if s.state == "WARN"),
                  key=lambda s: -price_by_product.get(s.product, 0.0))
    free = [[r.name, r.free_kg] for r in rooms]
    moves = []
    for lot in lots:
        left = lot.kg_at_risk
        for slot in free:
            if left <= 0:
                break
            take = min(left, slot[1])
            if take > 0:
                moves.append(Move(lot.product, take, slot[0]))
                slot[1] -= take
                left -= take
        if left > 0:
            moves.append(Move(lot.product, left, SELL))
    return moves
