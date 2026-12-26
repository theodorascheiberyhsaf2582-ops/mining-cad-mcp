"""One local stdio service. Reuse the existing catalogs and handlers, including their guards."""
import sys
from pathlib import Path

base=Path(__file__).resolve().parents[2]/"3dmine-control/scripts"
sys.path.insert(0,str(base))
import mine_mcp

if __name__=="__main__":
    mine_mcp.main("mining-cad")
