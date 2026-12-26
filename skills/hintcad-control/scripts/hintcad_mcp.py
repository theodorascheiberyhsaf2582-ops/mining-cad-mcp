"""Local hintcad tools. Stdio only. Uses the companion portable interpreter."""
from pathlib import Path
import sys

base=Path(__file__).resolve().parents[2]/"3dmine-control/scripts"
sys.path.insert(0,str(base))
import mine_mcp
if __name__=="__main__":
    mine_mcp.main("hintcad")
