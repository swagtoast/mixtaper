"""Songs Shazam hears for a moment inside a blend must not become tracks."""
from mixtaper.analysis import Analyzer, Occurrence
from mixtaper.recognize import Match


def occ(artist: str, title: str, t0: float, duration: float | None, *times: float) -> Occurrence:
    o = Occurrence(f"{artist}|{title}")
    for t in times:
        o.add(t, Match(key=title, title=title, artist=artist, offset=t - t0, duration=duration))
    return o


def cleaned(*occs: Occurrence) -> list[str]:
    a = Analyzer.__new__(Analyzer)
    a.occs = list(occs)
    a.occ_of = {t: o for o in occs for t, _ in o.hits}
    return [o.best.title for o in a._clean()]


# the outgoing track would end at 1337.6; the incoming one enters at 1328.0, a normal blend
OCEAN = ("SALVALAI", "Ocean", 1043.6, 294.0, 1089.4, 1124.5, 1159.6, 1266.1)
ODORE = ("Kukan Factory", "ODORE", 1328.0, 289.1, 1354.3, 1504.3, 1558.4, 1592.2)


def test_a_song_heard_once_in_a_hand_over_is_dropped():
    titles = cleaned(occ(*OCEAN), occ("A. P. Djordjevic", "Obliteration", 1281.7, None, 1297.0), occ(*ODORE))
    assert titles == ["Ocean", "ODORE"]


def test_a_song_heard_twice_between_better_recognised_tracks_is_dropped():
    monad = occ("SOIL & PIMP SESSIONS", "Monad", 1612.6, 377.2, 1626.0, 1776.0, 1926.0)
    honey = occ("andy joe", "Honey", 1867.9, 158.0, 1954.8, 1961.9)
    blue = occ("PRIMITIVE ART ORCHESTRA", "Blue Mist", 1983.6, 236.1, 1997.8, 2147.8, 2182.4, 2205.4)
    assert cleaned(monad, honey, blue) == ["Monad", "Blue Mist"]


def test_a_track_played_after_cutting_the_previous_one_short_is_kept():
    # the incoming track enters 2 minutes before the outgoing one would end: the DJ cut it,
    # so a short track in between is plausible
    odore = ("Kukan Factory", "ODORE", 1210.0, 289.1, 1236.0, 1300.0, 1400.0)
    titles = cleaned(occ(*OCEAN[:4], 1089.4, 1124.5), occ("X", "Interlude", 1170.0, 60.0, 1180.0), occ(*odore))
    assert titles == ["Ocean", "Interlude", "ODORE"]


def test_a_track_after_one_whose_end_was_never_heard_is_kept():
    # Summertime would end at 6:32, right where Back 2 Bass enters, but it was last heard at 2:45:
    # the DJ may well have cut it, and Sick House really plays in between
    summertime = occ("Yam Who?", "Summertime", 0.0, 392.2, 15.0, 165.0)
    sick_house = occ("Johnson", "Sick House", 140.0, 368.6, 315.0)
    back2bass = occ("Christopher Ledger", "Back 2 Bass", 395.0, 318.2, 427.5, 465.0, 527.6)
    assert cleaned(summertime, sick_house, back2bass) == ["Summertime", "Sick House", "Back 2 Bass"]


def test_another_hit_of_the_outgoing_track_is_kept():
    a = Analyzer.__new__(Analyzer)
    a.occs = [occ(*OCEAN), occ("SALVALAI", "Ocean", 1043.6, 294.0, 1297.0), occ(*ODORE)]
    a.occ_of = {t: o for o in a.occs for t, _ in o.hits}
    ocean, odore = a._clean()
    assert len(ocean.hits) == 5 and odore.best.title == "ODORE"     # merged into Ocean, not dropped


def test_a_well_recognised_track_is_never_dropped():
    titles = cleaned(occ(*OCEAN), occ("X", "Real", 1270.0, None, 1280.0, 1300.0, 1320.0), occ(*ODORE))
    assert "Real" in titles
