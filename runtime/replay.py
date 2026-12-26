"""Snapshot the resolved inputs at the sampler, independently of canvas state."""

from .lora_records import stock_row

FINAL_MODE = 'Final prompt'
EVENT = 'toasty_studio.render_inputs'


def prepare_final_prompt(payload):
    """A final prompt already includes its style, conversions and trigger words."""
    graph = payload.get('prompt')
    if not isinstance(graph, dict):
        return payload
    final = set()
    for key, node in graph.items():
        if not isinstance(node, dict) or node.get('class_type') != 'XStudioPrompt':
            continue
        fields = node.get('inputs', {})
        if fields.get('mode') == FINAL_MODE:
            final.add(str(key))
            fields.pop('directions', None)
        if fields.get('mode') == FINAL_MODE or fields.get('wildcard_mode') in ('fixed', 'reproduce'):
            fields.pop('converted_idea', None)
            fields.pop('tags_input', None)
    if final:
        for node in graph.values():
            if not isinstance(node, dict) or node.get('class_type') != 'XStudioFinish':
                continue
            fields = node.get('inputs', {})
            link = fields.get('prompt')
            if isinstance(link, list) and len(link) == 2 and str(link[0]) in final and link[1] == 0:
                fields['include_triggers'] = False
                fields['triggers'] = ''
    return payload


def _source(graph, link):
    if isinstance(link, list) and len(link) == 2:
        return graph.get(str(link[0]), {})
    return {}


def _support(graph, link, model_id):
    node = _source(graph, link)
    seen = set()
    while node.get('class_type') == 'LoraLoader' and str(link[0]) not in seen:
        seen.add(str(link[0]))
        link = node.get('inputs', {}).get('clip')
        node = _source(graph, link)
    kind = node.get('class_type')
    keys = {
        'CLIPLoader': ('clip_name', 'type'),
        'DualCLIPLoader': ('clip_name1', 'clip_name2', 'type'),
        'VAELoader': ('vae_name',),
        'CheckpointLoaderSimple': ('ckpt_name',)
    }.get(kind)
    if not keys or str(link[0]) == model_id:
        return None
    inputs = node.get('inputs', {})
    if not all(isinstance(inputs.get(k), str) for k in keys):
        return None
    return dict(type=kind, values={k:inputs[k] for k in keys})


def snapshot(record, graph):
    """Save only this Render's fields, including the exact strings sent to CLIP."""
    graph = graph or {}
    uid = record['render_id']
    fields = graph.get(uid, {}).get('inputs', {})
    idea = _source(graph, fields.get('family')).get('inputs', {})
    link = fields.get('model')
    stacks, stock, seen = {}, {}, set()
    model_id = None
    while isinstance(link, list) and link and str(link[0]) not in seen:
        key = str(link[0])
        seen.add(key)
        node = graph.get(key, {})
        kind, args = node.get('class_type'), node.get('inputs', {})
        if kind in ('UNETLoader', 'CheckpointLoaderSimple', 'XStudioCheckpointSweep'):
            model_id = key
            break
        if kind == 'Orion4DModelOnlyLoRAStack' and isinstance(args.get('lora_stack_json'), str):
            stacks[key] = args['lora_stack_json']
        if kind in ('LoraLoader', 'LoraLoaderModelOnly'):
            stock[key] = dict(type=kind, row=stock_row(kind, args))
        link = args.get('model')
    attention = record.get('attention', 'Auto')
    if attention.startswith('SDPA'):
        attention = 'SDPA'
    settings = dict(family=record['family'], checkpoint=record['model'],
        root=record.get('model_root') or ('checkpoints' if record['type']=='checkpoint' else 'diffusion_models'),
        cfg=record['cfg'], steps=record['steps'], sampler_name=record['sampler'],
        scheduler=record['scheduler'], attention=attention)
    if record.get('sweep'):
        settings['folder'] = record['sweep']['folder']
    for port in ('clip', 'vae'):
        support = _support(graph, fields.get(port), model_id)
        if support:
            settings[port] = support
    for key in ('keep', 'avoid'):
        if isinstance(idea.get(key), str):
            settings[key] = idea[key]
    replay = dict(seed=str(record['seed']), positive=record['positive'], negative=record['negative'],
                  width=record['width'], height=record['height'], mode=record['mode'])
    if type(idea.get('seed')) is int:
        replay['idea_seed'] = str(idea['seed'])
    return dict(render_id=uid, replay=replay, settings=settings, stacks=stacks, stock=stock)


def publish(record, graph):
    """Associate a live sampler frame with its owning job before the first step."""
    import logging
    try:
        from comfy_execution.utils import get_executing_context
        from server import PromptServer
        server = PromptServer.instance
        context = get_executing_context()
        if context and server.client_id:
            server.send_sync(EVENT, dict(prompt_id=context.prompt_id, **snapshot(record, graph)), server.client_id)
    except Exception:
        logging.exception('Studio could not publish the live favorite data.')
