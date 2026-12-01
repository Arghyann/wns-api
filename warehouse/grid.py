"""The 5x5 floor: columns A-E, rows 1-5. A1 is the transfer point."""
COLUMNS = "ABCDE"
ROWS = range(1, 6)
TRANSFER_POINT = "A1"
ALL_LOCATIONS = [f"{c}{r}" for r in ROWS for c in COLUMNS]
STORAGE_LOCATIONS = [loc for loc in ALL_LOCATIONS if loc != TRANSFER_POINT]
STORAGE_CAPACITY = len(STORAGE_LOCATIONS)  # 24


def normalize_location(raw):
    """Return canonical 'B2' form or None if not a valid grid label."""
    loc = str(raw or "").strip().upper()
    return loc if loc in ALL_LOCATIONS else None
