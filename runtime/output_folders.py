"""Image destinations relative to ComfyUI's shared output root."""
import datetime
from pathlib import PureWindowsPath
import re
import sys

from .prompts import BASE, FAMILIES

OUTPUT_FOLDERS = ['General', 'Alternate']
OUTPUT_WIDGET = (OUTPUT_FOLDERS, {
    'default': 'General',
    'tooltip': 'Switch the first directory of output_path. Save the workflow to remember both settings.'
})
DEFAULT_PATH = 'General/{model}/{date}'
PATH_WIDGET = ('STRING', {
    'default': DEFAULT_PATH, 'dynamicPrompts': False, 'multiline': False,
    'tooltip': 'Editable directory under output. {model} uses the base model and {date} uses the local save date. Clear to restore the default.'
})

# Output names are independent of loader paths, LoRA directories and filenames.
MODEL_FOLDERS = {
    'Krea 2': 'Krea2', 'MiniMax H3 Image': 'MiniMaxH3',
    'Flux 1D': 'flux', 'Flux 1 Kontext': 'flux',
    'Flux 2 Klein 9B': 'flux2', 'Flux 2 Klein 9B Base': 'flux2',
    'ZImageBase': 'Z-Image', 'MOSS Image Edit': 'MOSS-Image-Edit',
}


def file_stem(family):
    return re.sub('[^A-Za-z0-9_-]+', '-', family)[:38]


def path_template(output_folder, value='', root=None):
    """Keep the editable path separate from the expanded directory for this job."""
    if root is None:
        paths = sys.modules.get('folder_paths')
        root = paths.get_output_directory() if hasattr(paths, 'get_output_directory') else BASE/'output'
    if not isinstance(value, str):
        raise ValueError('Enter an output path.')
    relative = selected_path(value.strip() or DEFAULT_PATH, output_folder, 'output_path', root)
    path = PureWindowsPath(relative)
    if path.anchor or any(re.search(r'[<>:"|?*\x00-\x1f]|[ .]$', part) or PureWindowsPath(part).is_reserved()
                          for part in path.parts):
        raise ValueError('Use a valid directory inside the ComfyUI output folder.')
    return relative


def destination(output_folder, family, output_path=''):
    model = MODEL_FOLDERS.get(family) or file_stem(family)
    if not model or not model.strip('-_'):
        raise ValueError('Missing base model name.')
    template = path_template(output_folder, output_path)
    return template.replace('{model}', model).replace('{date}', datetime.date.today().isoformat())


def save_prefix(output_folder, family, output_path=''):
    return destination(output_folder, family, output_path) + '/' + file_stem(family)


class OutputPath:
    """Also usable in ordinary workflows without a Studio recipe."""
    CATEGORY = 'ToastyStudio'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('filename_prefix', 'path')
    DESCRIPTION = 'Connect filename_prefix to Save Image, or path to Image Saver. Edit output_path to customize both outputs.'

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': dict(output_folder=OUTPUT_WIDGET, family=(FAMILIES, {'default':'Krea 2'})),
                'optional': dict(output_path=PATH_WIDGET)}

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return datetime.date.today().isoformat()

    def run(self, output_folder, family, output_path=''):
        prefix = save_prefix(output_folder, family, output_path)
        return prefix, prefix.rsplit('/',1)[0]


PICKERS = ('SaveImage', 'Image Saver', 'Image Saver Simple')
SAVER_WIDGET = (OUTPUT_FOLDERS, {
    'toasty_picker': True,
    'default': 'General',
    'tooltip': 'Switch the first folder in the editable path or filename prefix. '
               'A connected Studio Output path controls its own folder. Use a relative path for this selector.'
})

# The other savers and old API requests still get the original submission
# defaults. Apply an actual picker selection later, after resolving input links.
SAVE_FIELDS = {
    'SaveImage': 'filename_prefix',
    'Image Saver': 'path',
    'Image Saver Simple': 'path',
    'Image Save': 'output_path',
    'MetaHubSaveImage': 'output_path',
    'MetaHubSaveNode': 'output_path',
    'Save Image With Prompt Data': 'filename_prefix',
    'SaveImageWithMetaData': 'subdirectory_name',
}


def selected_path(value, folder, field, root):
    """Replace just the classification layer. Leave tokens for the original saver."""
    if folder not in OUTPUT_FOLDERS:
        raise ValueError('Choose General or Alternate for the output folder.')
    path = PureWindowsPath(value)
    if path.anchor:
        base = PureWindowsPath(root)
        if path.root and not path.drive:
            base = PureWindowsPath(base.root, *base.parts[1:])
        if path.is_relative_to(base):
            path = path.relative_to(base)
        elif folder == 'General':
            # Preserve existing exports to other drives and applications.
            return value
        else:
            raise ValueError('Use a path relative to the ComfyUI output directory to save under Alternate.')
    if '..' in path.parts:
        raise ValueError('Remove parent-directory steps from the image output path.')
    parts = list(path.parts)
    prefix = field == 'filename_prefix'
    folders = parts[:-1] if prefix else parts
    if folders and folders[0].casefold() in ('general', 'alternate'):
        parts.pop(0)
    if prefix and not parts:
        parts.append('ComfyUI')
    return '/'.join([folder, *parts])


def with_picker(original, field):
    """Extend only the registered saver. PreviewImage and direct Python calls stay intact."""
    class FolderSaver(original):
        FUNCTION = 'save_with_folder'

        @classmethod
        def INPUT_TYPES(cls):
            schema = original.INPUT_TYPES()
            if field == 'filename_prefix':
                schema = dict(schema, hidden=dict(schema.get('hidden', {}), studio_save_id='UNIQUE_ID'))
            optional = dict(schema.get('optional', {}), output_folder=SAVER_WIDGET)
            return dict(schema, optional=optional)

        def save_with_folder(self, output_folder=None, studio_save_id=None, **inputs):
            if studio_save_id is not None:
                from .lora_records import native_metadata
                inputs['extra_pnginfo'] = native_metadata(inputs.get('prompt'), studio_save_id, inputs.get('extra_pnginfo'))
            if output_folder is not None:
                import folder_paths
                inputs[field] = selected_path(inputs[field], output_folder, field, folder_paths.get_output_directory())
            return getattr(self, original.FUNCTION)(**inputs)

    return FolderSaver


async def install_pickers(app):
    # aiohttp startup runs after all optional node packs have registered, in
    # either import order. No edits to ComfyUI or to the Image Saver package.
    import nodes
    for name in PICKERS:
        original = nodes.NODE_CLASS_MAPPINGS.get(name)
        if original is None:
            continue
        schema = original.INPUT_TYPES()
        if SAVE_FIELDS[name] not in schema.get('required', {}) or any(
                'output_folder' in schema.get(group, {}) for group in ('required','optional','hidden')):
            continue
        nodes.NODE_CLASS_MAPPINGS[name] = with_picker(original, SAVE_FIELDS[name])


def route_images(payload):
    graph = payload.get('prompt')
    if not isinstance(graph, dict):
        return payload
    for node in graph.values():
        if not isinstance(node, dict):
            continue
        kind = node.get('class_type')
        inputs = node.get('inputs')
        if not isinstance(kind, str) or kind not in SAVE_FIELDS or not isinstance(inputs, dict):
            continue
        field = SAVE_FIELDS[kind]
        if kind == 'SaveImageWithMetaData' and not inputs.get(field):
            field = 'filename_prefix'
        value = inputs.get(field, '' if kind.startswith('MetaHub') else None)
        if kind in PICKERS and 'output_folder' in inputs:
            # Keep the original helper authoritative for workflows that still use it.
            if isinstance(value, list) and value and graph.get(str(value[0]), {}).get('class_type') == 'XStudioOutputPath':
                inputs.pop('output_folder')
            continue
        if not isinstance(value, str):
            continue
        path = PureWindowsPath(value)
        if path.anchor or '..' in path.parts:
            continue
        prefix = field == 'filename_prefix'
        folders = path.parts[:-1] if prefix else path.parts
        if folders and folders[0].casefold() in ('general', 'alternate'):
            continue
        if prefix and not path.parts:
            value = 'ComfyUI'
        if kind == 'Image Save' and value == 'none':
            value = ''
        inputs[field] = 'General/' + value if value else 'General'
    return payload


def install():
    server = getattr(getattr(sys.modules.get('server'), 'PromptServer', None), 'instance', None)
    if server is not None and not getattr(server, 'toasty_output_folders', False):
        server.add_on_prompt_handler(route_images)
        server.app.on_startup.append(install_pickers)
        server.toasty_output_folders = True
