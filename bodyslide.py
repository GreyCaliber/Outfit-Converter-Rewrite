"""Read BodySlide's saved toggles and generate independent project groups."""
import hashlib
from pathlib import Path
import re
import xml.etree.ElementTree as ET


SELECTION = Path('CalienteTools/BodySlide/BuildSelection.xml')


def profile_dir(mods):
    """Active MO2 profile folder for a portable instance."""
    instance = mods.parent
    ini = (instance/'ModOrganizer.ini').read_text(encoding='utf-8-sig')
    match = re.search(r'^selected_profile=(?:@ByteArray\()?([^)\r\n]+?)\)?\s*$', ini, re.M)
    if not match:
        raise ValueError('Cannot resolve active MO2 profile')
    return instance/'profiles'/match[1]


def profile_file(mods, relative):
    """Portable JOJ instance. MO2 writes highest priority first in modlist.txt."""
    instance = mods.parent
    overwrite = instance / 'overwrite' / relative
    if overwrite.is_file():
        return overwrite
    profile = profile_dir(mods)/'modlist.txt'
    for line in profile.read_text(encoding='utf-8-sig').splitlines():
        if line.startswith('+'):
            path = mods/line[1:]/relative
            if path.is_file():
                return path
    return None


def selection_file(mods):
    return profile_file(mods, SELECTION)


def read_choices(mods, fingerprints):
    path = selection_file(mods)
    if path is None:
        return {}
    blob = path.read_bytes()
    root = ET.fromstring(blob)
    if root.tag != 'BuildSelection':
        raise ValueError(f'Unexpected root in {path}')
    fingerprints[path.relative_to(mods.parent).as_posix()] = hashlib.sha256(blob).hexdigest()
    choices = {}
    for node in root.findall('ZapChoice'):
        name, zap = node.get('project'), node.get('zap')
        value = node.get('choice', '').strip().lower()
        if not name or not zap or value not in ('true', 'false'):
            raise ValueError(f'Invalid ZapChoice in {path}: {node.attrib}')
        choices.setdefault(name, {})[zap] = value == 'true'
    return choices


def resolve_zaps(choices, source, rewrite=None):
    """Explicit off counts too. Unspecified controls keep their OSP defaults."""
    return {**choices.get(source, {}), **choices.get(rewrite, {})}


def slider_groups(group_name, projects, compat_groups):
    root = ET.Element('SliderGroups')
    seen = set()
    for name in [group_name, *compat_groups]:
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        group = ET.SubElement(root, 'Group', name=name)
        for project in projects:
            ET.SubElement(group, 'Member', name=project)
    ET.indent(root)
    return ET.ElementTree(root)
