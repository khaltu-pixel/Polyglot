"""Offline evaluation on aligned local UTF-8 files. Never print passages or use the production cache."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import time

from core import Engine, SPECIALISTS, NLLB13, new_report
from updater import VERSION

def main():
    parser = argparse.ArgumentParser(description="Évaluer un modèle installé avec un texte de référence, une ligne par passage.")
    parser.add_argument("source", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--src", default="deu_Latn")
    parser.add_argument("--dst", default="fra_Latn")
    parser.add_argument("--engine", choices=("opus", "nllb", "nllb13"), default="opus")
    parser.add_argument("--threads", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--limit", type=int, default=400)
    parser.add_argument("--trials", type=int, default=1)
    args = parser.parse_args()
    if args.limit < 1 or args.trials < 1:
        parser.error("Le volume et le nombre d’essais doivent être positifs.")
    try:
        import sacrebleu
    except ImportError:
        parser.error("Cette mesure facultative nécessite sacrebleu dans l’environnement de test.")
    src, ref = [file.read_text(encoding="utf-8-sig").splitlines() for file in (args.source, args.reference)]
    if not src or len(src) != len(ref):
        parser.error("Les deux fichiers doivent avoir le même nombre de lignes non nul.")
    src, ref = src[:args.limit], ref[:args.limit]
    if any(not a.strip() or not b.strip() for a,b in zip(src,ref)):
        parser.error("Les lignes vides ne sont pas admises dans l’échantillon.")
    base = Path(__file__).resolve().parent / "model"
    pair = args.src, args.dst
    if args.engine == "opus":
        if pair not in SPECIALISTS:
            parser.error("Aucun moteur spécialisé configuré pour ces langues.")
        base /= SPECIALISTS[pair]["dir"]
    elif args.engine == "nllb13":
        base /= NLLB13["dir"]
    if not (base / "model.bin").is_file():
        parser.error("Modèle absent de cette installation.")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    with tempfile.TemporaryDirectory() as td:
        engine = Engine(base, Path(td)/"test", "opus" if args.engine=="opus" else "nllb", args.threads, pair=pair)
        for trial in range(args.trials):
            engine.cache = Path(td)/str(trial)
            def run():
                report = new_report()
                start = time.perf_counter()
                values = engine.translate_many(src,*pair,1,report=report)
                return values, round(time.perf_counter()-start,4), dict(report["stats"])
            outputs, elapsed, stats = run()
            cached, replay, _ = run()
            print(json.dumps(dict(version=VERSION, src=args.src, dst=args.dst, engine=args.engine,
                threads=args.threads, trial=trial+1, passages=len(src), cold_seconds=elapsed, warm_seconds=replay,
                same_results=outputs==cached, replay_inference_calls=engine.stats["inference_calls"],
                sacrebleu=sacrebleu.__version__, chrf=round(sacrebleu.corpus_chrf(outputs,[ref]).score,3),
                bleu_13a=round(sacrebleu.corpus_bleu(outputs,[ref],tokenize="13a").score,3), counters=stats),
                ensure_ascii=False))
if __name__=="__main__":
    main()
