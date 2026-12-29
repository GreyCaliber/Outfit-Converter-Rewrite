"""Recover absent extremity records only from identical same-mod sources."""
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from assets import NifFile, osd_records


def geometry(path,label):
    with NifFile(str(path)) as nif:
        shape, = [s for s in nif.shapes if s.name==label]
        x = shape.global_to_skin
        return tuple(np.asarray(v).tobytes() for v in
                     (shape.verts,shape.tris,x.translation[:],x.rotation,x.scale,shape.has_global_to_skin))


def consensus(matches):
    if len(matches)<2:
        raise ValueError('Need two matching local hand or foot OSDs')
    first = next(iter(matches))
    if any(value!=matches[first] for value in matches.values()):
        raise ValueError('Conflicting local hand or foot records')
    return first


def matching_osd(osp,node,target,src,rel):
    """Match topology, local coordinates, transform and every requested key."""
    label, = [s.text for s in node.findall('Shape') if s.get('target')==target]
    if not any(word in label.lower() for word in ('hand','feet','foot')):
        return
    required = {}
    for slider in node.findall('Slider'):
        for d in slider.findall('Data'):
            if d.get('local')=='true' or not d.text:
                continue
            file,key = d.text.rsplit('\\',1)
            if Path(file).name!=rel.name:
                continue
            if d.get('target')!=target or any(slider.get(k)=='true' for k in ('zap','uv','invert','clamp')):
                return
            required[slider.get('name')] = key
    if not required:
        return
    expected = geometry(src,label)
    root = (osp.parents[1]/'ShapeData').resolve()
    matches,inputs = {},set()
    for candidate in sorted(osp.parent.glob('*.osp')):
        try:
            sets = ET.parse(candidate).findall('SliderSet')
        except ET.ParseError:
            continue
        for other in sets:
            if not any(s.text==label and s.get('target')==target for s in other.findall('Shape')):
                continue
            sources = set()
            for slider in other.findall('Slider'):
                name = slider.get('name')
                if name not in required or any(slider.get(k)=='true' for k in ('zap','uv','invert','clamp')):
                    continue
                for d in slider.findall('Data'):
                    if d.get('target')==target and d.get('local')=='true' and d.text:
                        file,_,key = d.text.rpartition('\\')
                        if key==required[name]:
                            sources.add((name,file))
            files = {file for _,file in sources}
            if len(files)!=1 or len(sources)!=len(required):
                continue
            folder = root/other.findtext('DataFolder')
            nif = (folder/other.findtext('SourceFile')).resolve()
            osd = (folder/files.pop()).resolve()
            if not all(p.is_relative_to(root) and p.is_file() for p in (nif,osd)):
                continue
            if geometry(nif,label)!=expected:
                continue
            records = osd_records(osd)
            if not all(key in records for key in required.values()):
                continue
            matches[osd] = tuple(records[key].tobytes() for key in required.values())
            inputs.update((candidate,nif,osd))
    if matches:
        return consensus(matches),inputs
