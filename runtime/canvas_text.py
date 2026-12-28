"""Carry Studio's resolved text into a saved workflow. Never execute imported nodes."""
from .direction import choose, split_framing, LABELS, OFF, ROLL
from .menus import canvas_choices, FIELDS
from .prompts import MEDIA

KEY = 'toasty_text_preview'
VERBATIM = 'Art direction was bypassed for the final prompt.'
EMPTY = 'Bypass. No additional art direction.'


def describe(values):
    # A library descriptor can span many lines. Show shorter controls first.
    keys = [k for k in ('subject', 'android_shell', *FIELDS, 'detail', 'auto_details') if k != 'style'] + ['style']
    return '\n'.join(LABELS.get(k, k.replace('_', ' ').capitalize()) + ' — ' + values[k]
                     for k in keys if values.get(k)) or EMPTY


def source(graph, link, types):
    if isinstance(link, list) and len(link) == 2 and isinstance(link[0], (str, int)):
        key = str(link[0])
        node = graph.get(key)
        if isinstance(node, dict) and node.get('class_type') in types and isinstance(node.get('inputs'), dict):
            return key, node['inputs']
    return '', {}


def idea_for(graph, render):
    key, idea = source(graph, render.get('family'), ('XStudioPrompt',))
    if key:
        return key, idea
    positive = render.get('positive')
    _, finish = source(graph, positive, ('XStudioFinish',))
    return source(graph, finish.get('prompt', positive), ('XStudioPrompt',))


def capture_inputs(payload):
    """Only add dependencies already evaluated on the Render branch.

    Save consumes the actual cached outputs even if only the sampler seed changed.
    The visible workflow, preview widgets and the sampler itself are untouched.
    """
    graph = payload.get('prompt')
    if not isinstance(graph, dict):
        return payload
    for node in graph.values():
        if not isinstance(node, dict) or node.get('class_type') != 'XStudioSave':
            continue
        fields = node.get('inputs', {})
        _, render = source(graph, fields.get('record'), ('XStudioCanvasRender', 'XStudioRender'))
        key, _ = idea_for(graph, render)
        if key:
            fields.setdefault('studio_notes', [key, 2])
            fields.setdefault('studio_direction', [key, 4])
    return payload


def text(value):
    return value if isinstance(value, str) else ''


def choices(inputs, art):
    """Store the editable instructions separately from the resulting text."""
    fields = split_framing(inputs) if isinstance(inputs, dict) else {}
    return dict(values={k: fields[k] for k in ('subject', *FIELDS, 'detail', 'auto_details') if isinstance(fields.get(k), str)},
                art=text(art))


def locked(extra, uid, positive):
    """Reuse only display data belonging to this exact final prompt."""
    workflow = (extra or {}).get('workflow')
    if not isinstance(workflow, dict) or not isinstance(workflow.get('nodes'), list):
        return None
    for node in workflow['nodes']:
        if not isinstance(node, dict) or str(node.get('id')) != str(uid) or node.get('type') != 'XStudioPrompt':
            continue
        props = node.get('properties')
        saved = props.get('studio_locked_art') if isinstance(props, dict) else None
        if isinstance(saved, dict) and saved.get('positive') == positive and text(saved.get('art')):
            return choices(saved.get('values'), saved['art'])
    return None


def image_choices(record, graph, workflow):
    """Recover the same choices for History and drag-to-favorite imports."""
    saved = (workflow.get('extra') or {}).get(KEY) if isinstance(workflow.get('extra'), dict) else None
    if isinstance(saved, dict) and saved.get('positive') == record.get('positive'):
        info = saved.get('direction')
        if isinstance(info, dict):
            return choices(info.get('values'), saved.get('art'))
        data = preview(record, graph, saved.get('notes'), saved.get('art'))
    else:
        data = preview(record, graph)
    return data and data['direction']


def historical(idea, graph, positive):
    """Older PNGs saved the prompt and API inputs but no text outputs.

    Use only the recorded text and safe local menu lookups. Don't run a
    wildcard, style node, language model, or prompt from a dropped file.
    """
    if idea.get('mode') == 'Final prompt':
        return 'Using the final prompt verbatim.', VERBATIM
    _, directions = source(graph, idea.get('directions'), ('XStudioDirection',))
    if not directions:
        return '', 'No art direction recorded.'
    menus = canvas_choices()
    values = split_framing({k: text(v) for k, v in directions.items()}, menus)
    seed = idea.get('seed')
    avoid = text(idea.get('avoid'))
    if type(seed) is not int or not 0 <= seed < 2**64 or len(avoid) > 1024 or avoid.count(',') > 64:
        values = {k: v for k, v in values.items() if v != ROLL}
        avoid = ''
    picked = choose(seed, values, avoid, menus)
    if values.get('detail'):
        picked['detail'] = values['detail']
    style = ''
    body = positive
    if directions.get('style_prompt'):
        if 'Style: ' in body and '. Subject: ' in body.split('Style: ', 1)[1]:
            style, body = body.split('Style: ', 1)[1].split('. Subject: ', 1)
        elif ' Style: ' in body:
            body, style = body.rsplit(' Style: ', 1)
        style = style.rstrip(' .')
    folded = body.casefold()
    confirmed = {}
    def present(v):
        candidate = v.rstrip(' .').casefold()
        return candidate and candidate in folded
    for key, value in picked.items():
        if key == 'style_position' or (key == 'style' and style):
            continue
        if present(value) or (key == 'style' and present(MEDIA.get(value, ''))):
            confirmed[key] = value
        elif values.get(key) == ROLL:
            # Pools can grow or be reordered. Only accept an unambiguous
            # literal from the recorded prompt when the seed no longer fits.
            hits = [v for v in menus[key][2:] if present(v)]
            if len(hits) == 1:
                confirmed[key] = hits[0]
    if style:
        confirmed['style'] = style
    if 'style_position' in picked and (style or 'style' in confirmed):
        if 'Style: ' in positive and '. Subject: ' in positive:
            confirmed['style_position'] = 'before prompt'
        elif ' Style: ' in positive:
            confirmed['style_position'] = 'after prompt'
    # Keep the compact summary close to the original notes output.
    non_traits = {'style', 'style_position', 'lighting', 'environment', 'place', 'color', 'palette'}
    summary = ' · '.join(LABELS.get(k, k.title()) + ' = ' + v
                         for k, v in confirmed.items() if k not in non_traits)
    if style:
        summary = ' | '.join(filter(None, [summary, 'Library style']))
    missing = [k for k in values if k in menus and values[k] not in ('', OFF, 'As written')
               and k not in confirmed and k != 'style_position']
    listing = describe(confirmed) if confirmed or not missing else ''
    if missing:
        listing = (listing + '\nUnconfirmed in this image — ' +
                   ', '.join(LABELS.get(k, k.capitalize()) for k in missing)).strip()
    return summary, listing


def preview(record, graph, notes=None, direction=None):
    if not isinstance(record, dict) or not text(record.get('positive')).strip() or not isinstance(graph, dict):
        return None
    uid = str(record.get('render_id', ''))
    types = ('XStudioCanvasRender', 'XStudioRender')
    if uid not in graph:
        ids = [k for k, n in graph.items() if isinstance(n, dict) and n.get('class_type') in types]
        uid = ids[0] if len(ids) == 1 else ''
    uid, render = source(graph, [uid, 0], types)
    if not uid:
        return None
    key, idea = idea_for(graph, render)
    if notes is None or direction is None:
        old_notes, old_art = historical(idea, graph, record['positive'])
        notes = notes if notes is not None else old_notes
        direction = direction if direction is not None else old_art
    def seed(value):
        return str(value) if type(value) is int and 0 <= value < 2**64 else ''
    family = text(record.get('family'))
    idea_seed = seed(idea.get('seed'))
    if not key:
        # Queue preview intentionally prunes Idea and locks the displayed
        # strings. Its raw notes still contain the original composition seed.
        parts = text(notes).split(' | ', 2)
        if len(parts) == 3 and parts[0] == family and len(parts[1]) <= 20 and parts[1].isdecimal():
            idea_seed = seed(int(parts[1]))
    _, raw = source(graph, idea.get('directions'), ('XStudioDirection',))
    return dict(render=uid, idea=key, positive=record['positive'], negative=text(record.get('negative')),
                direction=choices(raw, direction),
                family=family, seed=seed(record.get('seed')),
                ideaSeed=idea_seed, notes=text(notes), art=text(direction))


def for_save(extra, record, graph, notes, direction):
    workflow = (extra or {}).get('workflow')
    if not isinstance(workflow, dict):
        return extra
    data = preview(record, graph, notes, direction)
    if not data:
        return extra
    if not data['direction']['values']:
        # Locked replay or Queue preview skips the original direction branch.
        saved = locked(extra, data['idea'], data['positive'])
        if not saved:
            saved = (workflow.get('extra') or {}).get('toasty_queued_art')
        if isinstance(saved, dict) and saved.get('art') == data['art']:
            data['direction'] = choices(saved.get('values'), data['art'])
    # The saved copy alone gets this snapshot. A second Save in the same
    # graph must not inherit a previous branch's preview.
    props = {**(workflow.get('extra') or {}), KEY: data}
    return {**extra, 'workflow': {**workflow, 'extra': props}}


def from_image(data):
    from .idea_import import read_tags, obj
    tags, _ = read_tags(data)
    return preview(obj(tags.get('studio')), obj(tags.get('prompt')))
