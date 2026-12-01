from app.marches import comparatif, gardes, textes


def _chaines(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _chaines(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _chaines(v)


def test_textes_sans_marqueurs_non_tunisiens():
    """The derja blacklist (diacritics ignored) also covers the tn texts of textes.py and comparatif.py."""
    tout = [o for m in (textes, comparatif) for k, o in vars(m).items() if k.isupper() and isinstance(o, (dict, list, tuple))]
    fautes = [(s, mk) for s in _chaines(tout) if (mk := gardes.marqueurs_non_tunisiens(s))]
    assert not fautes, fautes
