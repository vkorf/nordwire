from nordwire.groove import AUDITION_PATTERN, audition_groove

PAD_NOTES = [60, 62, 64, 65, 67, 69]


def test_every_pad_has_two_bars():
    assert {len(steps) for steps in AUDITION_PATTERN.values()} == {32}


def test_groove_hits_every_pad():
    assert {hit["note"] for hit in audition_groove(PAD_NOTES, bpm=120)} == set(PAD_NOTES)


def test_groove_lasts_the_given_repeats():
    assert max(hit["t"] for hit in audition_groove(PAD_NOTES, bpm=120, repeats=1)) < 4.0


def test_groove_has_accents_normals_and_ghosts():
    assert {hit["velocity"] for hit in audition_groove(PAD_NOTES, bpm=120)} == {127, 96, 45}


def test_groove_uses_the_given_pad_notes():
    assert {hit["note"] for hit in audition_groove([36, 38, 42, 46, 48, 50], bpm=120)} == {36, 38, 42, 46, 48, 50}
