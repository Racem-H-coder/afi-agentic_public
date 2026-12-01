"""Arabic templates: « noun : number » instead of « number noun » (no agreement mechanism)."""
import re
from pathlib import Path

from app.marches import gabarits


AR = Path(gabarits.__file__).parent / "templates" / "ar.yaml"
NOMBRE_NOM = re.compile(r"\}\}\s+(?:صفقة|نقطة|قسط|إخلال|مقتطف|طلب عروض)(?![؀-ۿ])")


def test_ar_aucun_nombre_devant_un_nom_a_accorder():
    assert NOMBRE_NOM.findall(AR.read_text(encoding="utf-8")) == []
