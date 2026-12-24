"""Summarise PolyGLT's closed-schema reports locally. No network access."""
import argparse
import json
from pathlib import Path
from updater import history, analyse

def main():
    parser = argparse.ArgumentParser(description="Comparer les rapports techniques PolyGLT.")
    parser.add_argument("dossier", type=Path, nargs="?", default=Path(__file__).resolve().parent / "rapports",
                        help="Dossier rapports ou racine du dépôt privé cloné")
    args = parser.parse_args()
    if not args.dossier.is_dir():
        parser.error("Dossier introuvable")
    reports = {r["id"]: r for r in history(args.dossier)}
    if not reports:
        parser.error("Aucun rapport compatible trouvé")
    print(json.dumps(analyse(reports.values()), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
