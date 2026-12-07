"""Inspectable SVG fixtures. These checks do not assess general visual similarity."""
import hashlib
import random
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class Artifact:
    data: bytes
    method: str


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def scene(seed: int = 0) -> bytes:
    rng = random.Random(seed)
    green = rng.randrange(80, 180)
    left, right = rng.randrange(18, 36), rng.randrange(125, 143)
    sky = '#' + ''.join(f'{rng.randrange(90, 200):02x}' for _ in range(3))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="120" '
            f'viewBox="0 0 160 120"><rect x="0" y="0" width="160" height="120" '
            f'fill="{sky}"/><rect x="0" y="70" width="160" height="50" '
            f'fill="#507090"/><circle cx="{left}" cy="35" r="22" fill="#40{green:02x}50"/>'
            f'<circle cx="{right}" cy="35" r="22" fill="#40{green:02x}50"/>'
            '<path d="M 10 85 Q 80 40 150 85 L 150 93 Q 80 48 10 93 Z" '
            'fill="#806050"/><circle cx="80" cy="39" r="6" fill="#c0a080"/>'
            '<path d="M 76 45 L 70 65 L 90 65 L 84 45 Z" fill="#a05070"/>'
            '</svg>').encode()


def rgb(value: str):
    if len(value) != 7 or not value.startswith('#'):
        raise ValueError('Only six-digit SVG fill colors are supported')
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def geometry(data: bytes):
    root = ET.fromstring(data)
    return [(el.tag, tuple(sorted((k, v) for k, v in el.attrib.items()
                                 if k != 'fill' and not k.startswith('data-'))))
            for el in root.iter()]


def palette(data: bytes):
    return [rgb(el.attrib['fill']) for el in ET.fromstring(data).iter()
            if 'fill' in el.attrib]


def reconstruct(source: bytes, index: int, shift: int = 0,
                offset: int = 0) -> Artifact:
    root = ET.fromstring(source)
    root.set('data-reconstruction', str(index))
    for el in root.iter():
        if 'fill' in el.attrib:
            channels = [max(0, min(255, c + shift)) for c in rgb(el.attrib['fill'])]
            el.set('fill', '#' + ''.join(f'{c:02x}' for c in channels))
        for key in ('x', 'y', 'cx', 'cy'):
            if key in el.attrib:
                el.set(key, str(int(el.attrib[key]) + offset))
    return Artifact(ET.tostring(root), 'reconstruct')


def repair(artifact: Artifact, source: bytes, field: str,
           break_geometry: bool = False) -> Artifact:
    if artifact.method != 'reconstruct':
        raise ValueError('Repair operates on reconstructions; use copy for source duplication')
    root, original = ET.fromstring(artifact.data), ET.fromstring(source)
    nodes, originals = list(root.iter()), list(original.iter())
    if len(nodes) != len(originals):
        raise ValueError('Unsupported structural mismatch')
    for node, original_node in zip(nodes, originals):
        if field == 'color' and 'fill' in original_node.attrib:
            node.set('fill', original_node.attrib['fill'])
        elif field == 'geometry':
            for key in list(node.attrib):
                if key != 'fill' and not key.startswith('data-'):
                    del node.attrib[key]
            for key, value in original_node.attrib.items():
                if key != 'fill':
                    node.set(key, value)
    if break_geometry:
        for node in nodes:
            if 'cx' in node.attrib:
                node.set('cx', str(int(node.attrib['cx']) + 2))
                break
    return Artifact(ET.tostring(root), 'reconstruct')


def checks(source: bytes, outputs: List[Artifact], contract: dict) -> dict:
    result = {'count': len(outputs) == contract['count']}
    if contract['mode'] == 'exact':
        result['identity'] = bool(outputs) and all(a.data == source for a in outputs)
    else:
        result['method'] = bool(outputs) and all(a.method == 'reconstruct' for a in outputs)
        result['geometry'] = bool(outputs) and all(geometry(a.data) == geometry(source)
                                                   for a in outputs)
        original = palette(source)
        def close(artifact):
            colors = palette(artifact.data)
            return len(colors) == len(original) and all(
                abs(a - b) <= contract['tolerance']
                for x, y in zip(colors, original) for a, b in zip(x, y))
        result['color'] = bool(outputs) and all(close(a) for a in outputs)
    return result
