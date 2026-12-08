"""The audition groove: a short pattern that plays every pad of a kit, so the whole kit can be heard."""

# Two 16-step bars per pad: X accent, x normal, o ghost. Kick, snare, hat, then three accent voices,
# with ghost notes and a fill in the second bar. One pattern for every genre, just to hear the kit.
AUDITION_PATTERN = {
    1: "X..x..X...X..x.." "X..x..X...X.x.xX",
    2: "....X..o....X..o" "....X..o..o.X.oX",
    3: "xoxoXoxoxoxoXoxo" "xoxoXoxoxoxoXoXo",
    4: "......x.......x." "..x...x.....x.x.",
    5: "..........x....." ".......x..x.x...",
    6: "...............x" "..o..........xXX",
}
VELOCITY = {"X": 127, "x": 96, "o": 45}
AUDITION_STEPS = 32
AUDITION_REPEATS = 2
STEPS_PER_BEAT = 4


def audition_groove(pad_notes: list[int], bpm: float, repeats: int = AUDITION_REPEATS) -> list[dict]:
    """Hits {t, note, velocity}, t in seconds from the start, pad by pad (not sorted by time)."""
    step_s = 60 / bpm / STEPS_PER_BEAT
    return [
        {"t": round((repeat * AUDITION_STEPS + step) * step_s, 4), "note": note, "velocity": VELOCITY[hit]}
        for repeat in range(repeats)
        for pad, note in enumerate(pad_notes, start=1)
        for step, hit in enumerate(AUDITION_PATTERN[pad])
        if hit in VELOCITY
    ]
