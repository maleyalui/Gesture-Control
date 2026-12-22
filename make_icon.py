"""Creates assets/icon.ico"""
from pathlib import Path
from appicon import orb_icon

out = Path(__file__).parent / "assets" / "icon.ico"
out.parent.mkdir(exist_ok=True)
orb_icon(256).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", out)