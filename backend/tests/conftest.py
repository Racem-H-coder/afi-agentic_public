"""All committed tests run on the synthetic dataset (scripts/donnees_synthetiques.py), never on AFI data.
All tests in this public showcase repository run on generated synthetic datasets."""
import os
import tempfile
from pathlib import Path

_d = Path(tempfile.mkdtemp(prefix="afi_synth_"))
os.environ["AFI_RAW"] = str(_d / "raw")
os.environ["AFI_DB"] = str(_d / "afi.db")
os.environ["AFI_LLM"] = "off"  # never call an LLM from tests
os.environ["RATE_LIMIT"] = "off"  # the suite sends hundreds of requests from one IP; tests/test_securite.py turns it on

from scripts.donnees_synthetiques import ecrire  # noqa: E402
from app.marches.ingest_excel import ingerer  # noqa: E402

ecrire(_d / "raw")
ingerer()
