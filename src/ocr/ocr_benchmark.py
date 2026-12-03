"""I12.5a: ingredient OCR benchmark; standard library only, no OCR engine."""
import argparse
import json
import re
import unicodedata
from pathlib import Path

FIXTURE = Path(__file__).with_name('ocr_001.json')


def normalize(s):
    return ' '.join(unicodedata.normalize('NFKC', s).casefold().split())


def words(s):
    # Keep numbers, words, accents; disregard punctuation for token metric only.
    return re.findall(r'[^\W_]+', normalize(s), flags=re.UNICODE)


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(nxt[-1] + 1, row[j] + 1, row[j-1] + (x != y)))
        row = nxt
    return row[-1]


def score(reference, output):
    r, p = normalize(reference), normalize(output)
    rw, pw = words(reference), words(output)
    if not r or not rw:
        raise ValueError('Reference must contain ingredient text.')
    ce, we = distance(r, p), distance(rw, pw)
    return {'reference_chars': len(r), 'output_chars': len(p),
            'char_edits': ce, 'reference_words': len(rw), 'output_words': len(pw),
            'word_edits': we, 'cer_pct': round(100*ce/len(r), 2),
            'wer_pct': round(100*we/len(rw), 2)}


def fixture():
    return json.loads(FIXTURE.read_text(encoding='utf-8'))


def baseline():
    f = fixture()
    raw = f['raw_ocr']
    span = '\n'.join(raw.splitlines()[f['manual_span_start_line']-1:f['manual_span_end_line']])
    return {'case': f['id'], 'raw_full_label': score(f['reference'], raw),
            'manual_span_diagnostic_NOT_an_algorithm': score(f['reference'], span)}


def seed(root):
    f = fixture()
    dest = root / f['id']
    dest.mkdir(parents=True, exist_ok=True)
    files = {'reference.txt': f['reference'], 'ocr_raw.txt': f['raw_ocr'],
             'notes.txt': 'User-supplied full-label OCR; human transcription from original image. Keep image.png locally. Pilot/development sample, not held-out test.\n'}
    for name, value in files.items():
        path = dest/name
        if path.exists() and path.read_text(encoding='utf-8') != value:
            raise ValueError(f'Refusing to overwrite edited {path}')
    for name, value in files.items():
        path = dest/name
        if not path.exists():
            path.write_text(value, encoding='utf-8')
    return str(dest)


def evaluate(root, candidate):
    if not root.is_dir():
        raise ValueError(f'Dataset directory missing: {root}')
    rows, skipped = [], []
    for d in sorted(root.iterdir()):
        if not d.is_dir() or not d.name.startswith('ocr_'):
            continue
        files = [d/'reference.txt', d/'ocr_raw.txt'] + ([d/'ocr_candidate.txt'] if candidate else [])
        if any(not p.is_file() for p in files):
            skipped.append({'case':d.name, 'missing':[p.name for p in files if not p.is_file()]})
            continue
        ref, raw, *improved = [p.read_text(encoding='utf-8') for p in files]
        row = {'case':d.name, 'raw':score(ref, raw)}
        if candidate:
            row['candidate'] = score(ref, improved[0])
        rows.append(row)
    if not rows:
        raise ValueError('No complete cases. Seed or add references and OCR output first.')
    summary = {}
    for key in ['raw'] + (['candidate'] if candidate else []):
        s = [row[key] for row in rows]
        summary[key] = {'micro_cer_pct':round(100*sum(x['char_edits'] for x in s)/sum(x['reference_chars'] for x in s),2),
                        'micro_wer_pct':round(100*sum(x['word_edits'] for x in s)/sum(x['reference_words'] for x in s),2)}
    return {'evaluated_cases':len(rows), 'skipped_cases':skipped, 'summary':summary, 'cases':rows}


def self_test():
    import tempfile
    assert distance('kitten','sitting') == 3
    assert score('Milk, salt','MILK,\n salt')['cer_pct'] == 0
    assert score('Milk','')['wer_pct'] == 100
    assert score('a','a b c')['wer_pct'] == 200
    b = baseline()
    assert b['raw_full_label']['cer_pct'] > b['manual_span_diagnostic_NOT_an_algorithm']['cer_pct'] > 0
    with tempfile.TemporaryDirectory() as t:
        root=Path(t); d=Path(seed(root)); seed(root)
        assert evaluate(root,False)['evaluated_cases']==1
        (d/'ocr_candidate.txt').write_text('')
        assert evaluate(root,True)['summary']['candidate']['micro_wer_pct']==100
        (d/'reference.txt').write_text('changed')
        try: seed(root)
        except ValueError: pass
        else: raise AssertionError('seed overwrote changed file')
    print('PASS: edit distance, normalization, empty output, insertion errors, pilot fixture, dataset and overwrite protection')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('self-test'); sub.add_parser('baseline')
    s=sub.add_parser('seed'); s.add_argument('--dataset',type=Path,default=Path('data/ocr_benchmark'))
    s=sub.add_parser('evaluate'); s.add_argument('--dataset',type=Path,default=Path('data/ocr_benchmark')); s.add_argument('--candidate',action='store_true')
    s=sub.add_parser('score'); s.add_argument('--reference',required=True,type=Path); s.add_argument('--prediction',required=True,type=Path)
    a=p.parse_args()
    if a.cmd=='self-test': self_test(); return
    if a.cmd=='baseline': result=baseline()
    elif a.cmd=='seed': result={'seeded':seed(a.dataset)}
    elif a.cmd=='evaluate': result=evaluate(a.dataset,a.candidate)
    else: result=score(a.reference.read_text(encoding='utf-8'),a.prediction.read_text(encoding='utf-8'))
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=='__main__':
    try: main()
    except (OSError,ValueError) as e: raise SystemExit('STOP: '+str(e))
