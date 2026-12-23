"""Chronométrer la file sur un document local sans conserver le résultat ni toucher au cache habituel."""
import argparse
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path

def limit_intel():
    """Approximation Linux de contraintes CPU et mémoire. Ne simule pas macOS."""
    if sys.platform != 'linux' or platform.machine() != 'x86_64':
        raise SystemExit('Simulation réservée à Linux x86-64.')
    import resource
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) < 2 or 'avx2' not in Path('/proc/cpuinfo').read_text().split():
        raise SystemExit('Deux processeurs accessibles et AVX2 sont nécessaires.')
    os.sched_setaffinity(0, cpus[:2])
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    limit = min(x for x in (soft, hard, 6 * 2**30) if x != resource.RLIM_INFINITY)
    resource.setrlimit(resource.RLIMIT_AS, (limit, hard))
    os.environ.update(CT2_FORCE_CPU_ISA='AVX2', ONEDNN_MAX_CPU_ISA='AVX2',
                      DNNL_MAX_CPU_ISA='AVX2', MKL_ENABLE_INSTRUCTIONS='AVX2',
                      OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('document', type=Path)
    parser.add_argument('--source', default='deu_Latn')
    parser.add_argument('--cible', default='fra_Latn')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--simuler-intel', action='store_true')
    group.add_argument('--threads', type=int, choices=range(1, 9))
    args = parser.parse_args()
    if args.simuler_intel:
        limit_intel()
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
    from core import Engine, SPECIALISTS, specialist_ready, physical_cores, ocr_backend
    from workshop import Queue, FORMATS
    from updater import VERSION

    root = Path(__file__).resolve().parent
    pair = (args.source, args.cible)
    threads = 2 if args.simuler_intel else args.threads or min(8, physical_cores())
    ext = args.document.suffix.lower()
    if ext.lstrip('.') not in FORMATS or pair[0] == pair[1]:
        raise SystemExit('Vérifiez le format et les deux langues.')
    model = root / 'model'
    specialist = specialist_ready(root, pair)
    chosen = model / SPECIALISTS[pair]['dir'] if specialist else model
    kind = 'opus' if specialist else 'nllb'
    options = dict(kind=kind, threads=threads, pair=pair, src=pair[0], dst=pair[1], beam=1,
                   target='pdf' if ext == '.pdf' else None, ocr=bool(ocr_backend()))
    data = args.document.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        cache = Path(tmp) / 'cache.sqlite3'
        def factory(options, samples):
            engine = Engine(chosen, cache, kind, threads, pair=pair, defer=True)
            engine.profile_path = Path(tmp) / 'cpu-profiles.json'
            if specialist and (model / 'model.bin').is_file():
                backup = []
                def fallback(text, src, dst):
                    if not backup:
                        backup.append(Engine(model, cache, 'nllb', min(threads, 2), defer=True))
                    out = backup[0].translate(text, src, dst, 2)
                    return '' if backup[0].untranslated else out
                engine.fallback = fallback
            return engine

        queue = Queue(tmp, factory)
        for run in (1, 2):
            jid = queue.add('document' + ext, data, options)
            while True:
                job = next(j for j in queue.list() if j['id'] == jid)
                if job['status'] not in ('en attente', 'en cours'):
                    break
                time.sleep(.025)
            if job['status'] != 'terminé':
                raise SystemExit('Échec du test local. Vérifiez le moteur et le format.')
            report = job['report']
            perf = report['performance']
            result = dict(version=VERSION, essai=run, systeme=platform.system(), simulation=args.simuler_intel,
                          moteur=kind, threads=threads, secondes=round(job['elapsed'], 4),
                          passages=job['total'], alertes=len(report.get('issues', [])),
                          pages_illisibles=sum(p.get('status')=='unread' for p in report.get('pdf', [])),
                          calcul=perf.get('device'), groupes=perf.get('workers'),
                          appels=perf.get('inference_calls'), reutilisation=bool(perf.get('document_reused')))
            if sys.platform in ('linux','darwin'):
                import resource
                peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                result['pic_processus_mio'] = round(peak / (2**20 if sys.platform=='darwin' else 1024),1)
            print(json.dumps(result, ensure_ascii=False), flush=True)

if __name__ == '__main__':
    main()
