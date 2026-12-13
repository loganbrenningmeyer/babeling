"""Package and verify saved alignments offline, then produce the remaining worklist.

Run from the Babeling repository root. No Modal client or production access.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BATCHES = [(HERE.parent / 'pilot.csv', ROOT / 'work/pair-pilot', 600),
           (HERE / 'jobs.csv', ROOT / 'work/pair-5000', 5000)]
ARCHIVE = HERE / 'alignments-5600.zip'
APP = 'babelingtestuser/main/babeling-align-student-t4/ap-wLDg9aMseuAgkZaX0BaAgv'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_jobs(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def key(row):
    return '-'.join(row[field] for field in ('book', 'reader_page', 'left', 'right'))


def pack():
    index = {}
    partial = ARCHIVE.with_suffix('.partial')
    with ZipFile(partial, 'w', ZIP_DEFLATED, compresslevel=3) as archive:
        for manifest, work, size in BATCHES:
            rows = read_jobs(manifest)
            checks = json.loads((work / 'final.json').read_bytes())
            inputs = json.loads((work / 'inputs.json').read_bytes())
            if len(rows) != size or set(inputs) != set(checks):
                raise ValueError(f'Incomplete batch in {work}')
            for row in rows:
                name = key(row)
                if name in index or not checks[name]['valid']:
                    raise ValueError(name)
                request = json.dumps(inputs[name], sort_keys=True).encode()
                raw = (work / 'raw' / (name + '.json')).read_bytes()
                output = (work / 'verified' / (name + '.json')).read_bytes()
                if size == 5000 and json.loads(raw)['input_sha256'] != sha(request):
                    raise ValueError(f'Stale input for {name}')
                for kind, content in [('request', request), ('raw', raw), ('verified', output)]:
                    archive.writestr(f'{kind}/{name}.json', content)
                index[name] = dict(job=row, request=sha(request), raw=sha(raw),
                                   verified=sha(output), checks=checks[name])
    # Write the index inside the archive so recovery needs no other run files.
    with ZipFile(partial, 'a', ZIP_DEFLATED) as archive:
        archive.writestr('index.json', json.dumps(dict(app=APP, records=index)))
    verify(partial)
    partial.replace(ARCHIVE)
    (HERE / 'SHA256SUMS').write_text(f'{sha(ARCHIVE.read_bytes())}  {ARCHIVE.name}\n')


def verify(path):
    all_jobs = read_jobs(HERE.parent / 'all.csv')
    catalog = {key(row): row for row in all_jobs}
    if len(catalog) != 77730 or len(catalog) != len(all_jobs):
        raise ValueError('Unexpected catalog size or duplicate jobs')
    with ZipFile(path) as archive:
        data = json.loads(archive.read('index.json'))
        index = data['records']
        if data['app'] != APP or len(index) != 5600:
            raise ValueError('Wrong deployment or incomplete cache')
        for name, entry in index.items():
            if catalog[name] != entry['job'] or not entry['checks']['valid']:
                raise ValueError(f'Release, text hash, payload ID or validation mismatch for {name}')
            for kind in ('request', 'raw', 'verified'):
                payload = archive.read(f'{kind}/{name}.json')
                if sha(payload) != entry[kind]:
                    raise ValueError(f'Bad {kind} digest for {name}')
    pending = [row for row in all_jobs if key(row) not in index]
    tmp = HERE / 'remaining.tmp'
    with tmp.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(all_jobs[0]))
        writer.writeheader()
        writer.writerows(pending)
    tmp.replace(HERE / 'remaining.csv')
    print(f'{len(index)} reusable page pairs, {len(pending)} remaining')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pack', action='store_true', help='Build archive from both local runs')
    if parser.parse_args().pack:
        pack()
    else:
        if sha(ARCHIVE.read_bytes()) != (HERE / 'SHA256SUMS').read_text().split()[0]:
            raise ValueError('Archive checksum mismatch')
        verify(ARCHIVE)
