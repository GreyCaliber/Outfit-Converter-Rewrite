"""Find out from the active plugins whether an armor hides the female body in game."""
from collections import defaultdict
import mmap
import struct
import zlib

from bodyslide import profile_dir

BODY_SLOT = 32
MASTERS = ('skyrim.esm','update.esm','dawnguard.esm','hearthfires.esm','dragonborn.esm')


def subrecords(data):
    i = 0
    while i+6<=len(data):
        kind,size = data[i:i+4],struct.unpack_from('<H',data,i+4)[0]
        yield kind,data[i+6:i+6+size]
        i += 6+size


def mesh_key(path):
    path = path.casefold().replace('/','\\').removeprefix('meshes\\').removesuffix('.nif')
    return path[:-2] if path.endswith(('_0','_1')) else path


def active_plugins(instance):
    """Winning file of every active plugin, in load order."""
    profile = profile_dir(instance/'mods')
    lines = lambda f: (profile/f).read_text(encoding='utf8',errors='replace').splitlines()
    folders = [instance/'overwrite',*(instance/'mods'/l[1:] for l in lines('modlist.txt') if l.startswith('+')),
               instance/'Stock Game/Data']
    files = {}
    for folder in folders:
        if folder.is_dir():
            for p in folder.iterdir():
                if p.suffix.casefold() in ('.esp','.esm','.esl'):
                    files.setdefault(p.name.casefold(),p)
    on = {l[1:].strip().casefold() for l in lines('plugins.txt') if l.startswith('*')}|set(MASTERS)
    order = [l.strip().casefold() for l in lines('loadorder.txt') if l.strip() and not l.startswith('#')]
    return [files[n] for n in order if n in files and (n in on or n.startswith('cc'))]


def read_plugin(path,addons,armors):
    """Add ARMA and ARMO records. Later plugins replace earlier ones with the same ID."""
    if path.stat().st_size<24:
        return
    with open(path,'rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as b:
        size = struct.unpack_from('<I',b,4)[0]
        names = [d.rstrip(b'\0').decode('cp1252').casefold() for k,d in subrecords(b[24:24+size]) if k==b'MAST']
        names.append(path.name.casefold())
        key = lambda n: (names[min(n>>24,len(names)-1)],n&0xffffff)
        i = 24+size
        while i+24<=len(b):
            size,label = struct.unpack_from('<I',b,i+4)[0],b[i+8:i+12]
            k,end = i+24,i+size
            while label in (b'ARMA',b'ARMO') and k<end:
                length,flags,form = struct.unpack_from('<III',b,k+4)
                if b[k:k+4]==b'GRUP':
                    k += 24
                    continue
                data = b[k+24:k+24+length]
                k += 24+length
                if flags&0x40000:
                    data = zlib.decompress(data[4:])
                slots,mesh,links = 0,None,[]
                for kind,d in subrecords(data):
                    if kind in (b'BOD2',b'BODT') and len(d)>=4:
                        slots = struct.unpack_from('<I',d)[0]
                    elif kind==b'MOD3':
                        mesh = mesh_key(d.rstrip(b'\0').decode('cp1252','replace'))
                    elif kind==b'MODL' and len(d)==4:
                        links.append(key(struct.unpack('<I',d)[0]))
                if label==b'ARMA':
                    addons[key(form)] = slots,mesh
                else:
                    armors[key(form)] = slots,links
            i = end


def armor_table(plugins):
    addons,armors,table = {},{},defaultdict(list)
    for path in plugins:
        read_plugin(path,addons,armors)
    for slots,links in armors.values():
        # A missing addon might draw the body, so it counts as one.
        body = any(a not in addons or 'femalebody' in (addons[a][1] or '') for a in links)
        for a in links:
            if a in addons and addons[a][1]:
                covered = bool((slots|addons[a][0])>>(BODY_SLOT-30)&1)
                table[addons[a][1]].append(covered and not body)
    return dict(table)


def load_armor_table(instance):
    """Build armor_table for an MO2 instance, warning once and returning None on failure."""
    try:
        return armor_table(active_plugins(instance))
    except Exception as exc:
        print(f'WARNING: Could not read active plugins for body visibility ({exc}); keeping skin scoring.',flush=True)
        return None


def body_state(entry,output,table):
    """'own', 'hidden', 'shown', 'unused' or 'unknown'. Only 'hidden' means skin cannot appear."""
    if not entry.get('body_source') or entry.get('partial_source'):
        return 'own'
    if table is None:
        return 'unknown'
    uses = table.get(mesh_key(output))
    return 'unused' if not uses else 'hidden' if all(uses) else 'shown'
