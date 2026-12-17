from scripts.universe import SP_500, UNIVERSE


def test_s_and_p_500_components_are_in_seed_universe():
    assert len(SP_500) == 503
    assert {"AOS", "BRK.B", "NVDA"}.issubset(SP_500)
    assert set(SP_500).issubset(UNIVERSE)


def test_seed_universe_deduplicates_s_and_p_500_overlap():
    assert len(UNIVERSE) == len(set(UNIVERSE))
    assert {"SN", "RKT", "LNG", "ROIV"}.issubset(UNIVERSE)
    assert not {"EA", "WBD", "TECH", "AES"}.intersection(UNIVERSE)
