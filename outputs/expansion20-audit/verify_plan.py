import expand_catalog as e, time, fcntl, shutil, json
from pathlib import Path
from contextlib import ExitStack
for name in ('expansion20','expansion20b'):
 d=e.ROOT/'work'/name
 with ExitStack() as stack:
  fcntl.flock(stack.enter_context((d/'run.lock').open('a')),fcntl.LOCK_EX|fcntl.LOCK_NB)
  plan=e.build.read(d/'preflight.json')
  assert not list((d/'bundles').glob('*/'+e.build.PENDING_REPAIR))
  books=e.coordinator.prepare(d/'selection.json',d/'editions',d/'bundles',stack,time.monotonic(),resume_prepared=True)
  assert [e.audit(b) for b in books]==plan['books']
  assert e.sha((d/'selection.json').read_bytes())==plan['selection']
  assert {p.name:e.sha(p.read_bytes()) for p in (d/'editions').glob('*.pagination.json')}==plan['sidecars']
  code={k:e.sha((e.ROOT/k).read_bytes()) for k in plan['code']}
  assert {k for k in code if code[k]!=plan['code'][k]}=={'scripts/repair_catalog.py','scripts/catalog_pagination.py','scripts/catalog_translation_validation.py','scripts/catalog_boundaries.py','services/api/src/api/services/translation_pipeline.py'}
  print('Validated',name,flush=True)
  if __import__('sys').argv[1:] == ['apply']:
   archive=d/'preflight.before-run1-validation.json'
   assert not archive.exists()
   shutil.copy2(d/'preflight.json',archive)
   e.build.save(d/'preflight.json',dict(plan,code=code))
