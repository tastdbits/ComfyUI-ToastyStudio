"""Keep applied model patches separate from editable, possibly disabled stack rows."""
import json
import math
import sys
from pathlib import PureWindowsPath


def stack_rows(raw):
    """Best effort for older PNGs and cached prompts without a model attachment."""
    if not isinstance(raw, str):
        return []
    try:
        state = json.loads(raw)
    except (ValueError, RecursionError):
        return []
    if isinstance(state, dict):
        state = state.get('rows') if state.get('stack_enabled') is not False else []
    rows = []
    for row in state if isinstance(state, list) else []:
        if not isinstance(row, dict) or not row.get('enabled', True):
            continue
        name = row.get('name')
        try:
            strength = float(row.get('strength', 1))
        except (ValueError, TypeError, OverflowError):
            continue
        if not isinstance(name, str) or not name.strip() or not strength or not math.isfinite(strength):
            continue
        item = dict(name=name.strip(), strength=max(-100., min(100., strength)), clip=0.)
        if isinstance(row.get('trigger_text'), str):
            item.update(trigger=row['trigger_text'], trigger_source='Manual')
        rows.append(item)
    return rows


def stock_row(kind, args):
    if kind not in ('LoraLoader', 'LoraLoaderModelOnly'):
        return None
    name, strength = args.get('lora_name'), args.get('strength_model')
    clip = args.get('strength_clip') if kind == 'LoraLoader' else 0.
    if not isinstance(name, str) or not name or not all(
            type(v) in (float, int) and math.isfinite(v) for v in (strength, clip)):
        return None
    return dict(name=name, strength=strength, clip=clip)


def connected_stacks(graph, link, recorded=None, include_stock=False):
    """Follow the MODEL input only. Reading the whole workflow would mix sibling renders."""
    seen, groups = set(), []
    while isinstance(link, list) and link and str(link[0]) not in seen:
        key = str(link[0])
        seen.add(key)
        node = graph.get(key, {})
        args = node.get('inputs', {})
        if node.get('class_type') == 'Orion4DModelOnlyLoRAStack':
            rows = (recorded or {}).get(key)
            groups.append(rows if isinstance(rows, list) else stack_rows(args.get('lora_stack_json')))
        elif include_stock:
            row = stock_row(node.get('class_type'), args)
            if row and (row['strength'] or row['clip']):
                groups.append([row])
        link = args.get('model')
    return [row for group in reversed(groups) for row in group]


def record_model(recipe, model, graph, uid, extra):
    read = getattr(model, 'get_attachment', None)
    applied = read('orion4d_loras') if read else None
    if not applied:
        inputs = (graph or {}).get(str(uid), {}).get('inputs', {})
        link = inputs.get('stacked_model', inputs.get('model'))
        applied = connected_stacks(graph or {}, link, (extra or {}).get('orion4d_loras'), include_stock=True)
    if applied:
        recipe['loras'] = [*recipe.get('loras', []), *applied]


def external_rows(rows):
    return [dict(row, weight=row['strength']) for row in rows]


def native_metadata(prompt, uid, extra):
    """Scope the standard Save Image metadata even if Orion was cached this run."""
    if not prompt or not any(n.get('class_type') == 'Orion4DModelOnlyLoRAStack' for n in prompt.values()):
        return extra
    meta = dict(extra or {})
    recorded = meta.pop('orion4d_loras', {})
    link = prompt.get(str(uid), {}).get('inputs', {}).get('images')
    seen = set()
    while isinstance(link, list) and link and str(link[0]) not in seen:
        key = str(link[0])
        seen.add(key)
        inputs = prompt.get(key, {}).get('inputs', {})
        if 'model' in inputs or 'stacked_model' in inputs:
            rows = connected_stacks(prompt, inputs.get('stacked_model', inputs.get('model')), recorded)
            if rows:
                nodes = getattr(sys.modules.get('nodes'), 'NODE_CLASS_MAPPINGS', {})
                resolve = getattr(nodes.get('Orion4DModelOnlyLoRAStack'), 'cached_record', None)
                if resolve:
                    rows = [row if 'sha256' in row else resolve(row) for row in rows]
                meta['loras'] = external_rows(rows)
            return meta
        link = next((inputs[k] for k in ('samples','image','images','latent_image','guider')
                     if isinstance(inputs.get(k), list)), None)
    # A custom intermediary may not expose the usual IMAGE/LATENT ports.
    return extra


def parameters(record, rows):
    tags, hashes = [], []
    for row in rows:
        name = PureWindowsPath(row['name']).stem
        tags.append(f"<lora:{name}:{row['strength']:g}>")
        if row.get('sha256'):
            hashes.append(f"{name}: {row['sha256'][:12]}")
    positive = ' '.join([record.get('positive', ''), *tags]).strip()
    settings = (f"Steps: {record.get('steps', '')}, Sampler: {record.get('sampler', '')}, "
                f"Schedule type: {record.get('scheduler', '')}, CFG scale: {record.get('cfg', '')}, "
                f"Seed: {record['seed']}, Size: {record.get('width', '')}x{record.get('height', '')}, "
                f"Model: {PureWindowsPath(record.get('model', '')).stem}")
    if hashes:
        settings += ', Lora hashes: "' + ', '.join(hashes) + '"'
    return positive + '\nNegative prompt: ' + record.get('negative', '') + '\n' + settings


def save_studio(saver, images, prefix, prompt, extra, record):
    """ComfyUI JSON-encodes every extra field. A1111 needs literal multiline parameters."""
    meta = dict(extra or {}, studio=record)
    meta.pop('orion4d_loras', None)
    rows = record.get('loras') or []
    if not rows:
        return saver.save_images(images, prefix, prompt, meta)
    from comfy.cli_args import args
    if args.disable_metadata:
        return saver.save_images(images, prefix, prompt, meta)
    import folder_paths
    import numpy as np
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo
    from pathlib import Path

    meta['loras'] = external_rows(rows)
    meta['imagemetahub_data'] = dict(
        generator='ComfyUI', prompt=record.get('positive',''), negativePrompt=record.get('negative',''),
        sampler_name=record.get('sampler',''), loras=[dict(name=r['name'],weight=r['strength']) for r in rows],
        **{k:record[k] for k in ('model','seed','steps','cfg','scheduler','width','height','vae') if k in record})
    png = PngInfo()
    if prompt is not None:
        png.add_text('prompt', json.dumps(prompt))
    for key, value in meta.items():
        if key not in ('parameters', 'prompt'):
            png.add_text(key, json.dumps(value))
    png.add_text('parameters', parameters(record, rows))
    directory, name, counter, subfolder, _ = folder_paths.get_save_image_path(
        prefix + saver.prefix_append, saver.output_dir, images.shape[2], images.shape[1])
    results = []
    for i, image in enumerate(images):
        filename = name.replace('%batch_num%', str(i)) + f'_{counter+i:05}_.png'
        pixels = np.clip(255. * image.cpu().numpy(), 0, 255).astype(np.uint8)
        Image.fromarray(pixels).save(Path(directory)/filename, pnginfo=png, compress_level=saver.compress_level)
        results.append(dict(filename=filename, subfolder=subfolder, type=saver.type))
    return {'ui': {'images': results}, 'result': (images,)}
