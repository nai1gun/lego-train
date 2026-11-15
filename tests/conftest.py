# Makes "import train_state", "import ble_link" etc. work in every test file.
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
