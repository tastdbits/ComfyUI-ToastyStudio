"""Shared read-only view of Studio's per-model sampling settings."""
import json
import os
from . import MAX_STEPS, MAX_CFG, valid_cfg, valid_steps, weights
from .settings import CONFIG

DEFAULT_PATH=CONFIG.with_name('model-sampling.json')
FIELDS=('sampler','scheduler','steps','cfg')


def validate(settings):
    for k in ('sampler','scheduler'):
        if k in settings and (not isinstance(settings[k],str) or not settings[k]):
            raise ValueError('Invalid '+k+'.')
    if 'steps' in settings and not valid_steps(settings['steps']):
        raise ValueError(f'Steps must be a whole number from 1 to {MAX_STEPS:,}.')
    if 'cfg' in settings and not valid_cfg(settings['cfg']):
        raise ValueError(f'CFG must be a number from 0 to {MAX_CFG:g}.')

def read_defaults(path=DEFAULT_PATH):
    if not path.exists():return {}
    rows=json.loads(path.read_text('utf-8-sig'))
    if not isinstance(rows,list):raise ValueError('Invalid model defaults file.')
    result={}
    index=weights()
    for row in rows:
        if not isinstance(row,dict) or not all(isinstance(row.get(k),str) and row[k] for k in ('family','model')):
            raise ValueError('Invalid model default. Check '+str(path))
        f=row['family']
        model=os.path.normpath(row['model'])
        if f in index.kinds:model=index.resolve(index.kinds[f],model)
        settings={k:row[k] for k in FIELDS if k in row}
        validate(settings)
        if settings:result[f,model]=settings
    return result

