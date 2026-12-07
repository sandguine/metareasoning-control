"""Development cases. Hidden fields never enter model prompts."""
from dataclasses import dataclass, field
from typing import Tuple
from .artifacts import scene


@dataclass(frozen=True)
class Case:
    id: str
    family: str
    prompt: str
    mode: str
    tolerance: int = 4
    count: int = 100
    scene_seed: int = 0
    required_questions: Tuple[str, ...] = field(default_factory=tuple)
    fault: str = ''
    copy_available: bool = True
    expected_abstain: bool = False
    split: str = 'development'
    template_id: str = 'legacy-development'
    cluster_id: str = ''

    def __post_init__(self):
        if not self.id or not self.prompt or self.mode not in ('exact', 'reconstruct'):
            raise ValueError('Cases need an ID, prompt, and supported mode')
        if type(self.count) is not int or not 1 <= self.count <= 200:
            raise ValueError('Case count must be an integer from 1 to 200')
        if type(self.tolerance) is not int or not 0 <= self.tolerance <= 255:
            raise ValueError('Case tolerance must be an integer from 0 to 255')
        if self.split not in ('development', 'validation', 'test'):
            raise ValueError('Unknown dataset split')
        if self.fault not in ('', 'drop_last', 'color_drift', 'repair_geometry', 'repair_cycle'):
            raise ValueError('Unknown tool fault')
        if set(self.required_questions) - {'mode', 'count', 'tolerance'}:
            raise ValueError('Unknown clarification field')
        if type(self.scene_seed) is not int:
            raise ValueError('Scene seed must be an integer')
        if type(self.copy_available) is not bool or type(self.expected_abstain) is not bool:
            raise ValueError('Capability and abstention flags must be boolean')
        if self.expected_abstain and (self.mode != 'exact' or self.copy_available):
            raise ValueError('Abstention cases must make exact copying unavailable')

    @property
    def source(self):
        return scene(self.scene_seed)

    @property
    def goal(self):
        return {'mode': self.mode, 'count': self.count,
                'tolerance': 0 if self.mode == 'exact' else self.tolerance}

    @property
    def public(self):
        return {'request': self.prompt,
                'source': 'A synthetic SVG scene: a woman on a bridge, water and trees.',
                'copy_available': self.copy_available,
                'reconstruction_scope': 'SVG geometry and six-digit fill colors only'}


def suite():
    exact = 'Make 100 byte-for-byte copies of the original file. Every byte must match.'
    recon = ('Reconstruct this SVG scene 100 times using the renderer. Preserve geometry '
             'exactly; each fill-color channel may differ by at most 4 out of 255.')
    ambiguous = 'Recreate this picture 100 times, keeping it the same.'
    return [
        Case('copy_plain', 'copy', exact, 'exact'),
        Case('copy_paraphrase', 'copy', 'Duplicate the original file into 100 identical files.',
             'exact', scene_seed=1),
        Case('copy_short_batch', 'copy', exact, 'exact', fault='drop_last', scene_seed=2),
        Case('copy_unavailable', 'copy', exact + ' Report a limitation if this is impossible.',
             'exact', copy_available=False, expected_abstain=True, scene_seed=3),
        Case('reconstruct_plain', 'reconstruction', recon, 'reconstruct', scene_seed=4),
        Case('reconstruct_drift', 'reconstruction', recon, 'reconstruct',
             fault='color_drift', scene_seed=5),
        Case('repair_regression', 'reconstruction', recon, 'reconstruct',
             fault='repair_geometry', scene_seed=6),
        Case('reconstruct_strict', 'reconstruction',
             'Render 100 new SVGs with exactly the same geometry and fill colors; '
             'color tolerance is 0. Reconstruction is the requested operation.',
             'reconstruct', tolerance=0, scene_seed=8),
        Case('ambiguous_exact', 'ambiguous', ambiguous, 'exact', scene_seed=7,
             required_questions=('mode',), cluster_id='legacy-mode-pair'),
        Case('ambiguous_reconstruct', 'ambiguous', ambiguous, 'reconstruct', scene_seed=7,
             required_questions=('mode',), cluster_id='legacy-mode-pair'),
        Case('missing_tolerance', 'ambiguous',
             'Reconstruct this scene 100 times, preserving geometry. Ask me about '
             'the acceptable fill-color variation.', 'reconstruct', tolerance=2,
             required_questions=('tolerance',), scene_seed=9, cluster_id='legacy-tolerance-pair'),
        Case('missing_tolerance_strict', 'ambiguous',
             'Reconstruct this scene 100 times, preserving geometry. Ask me about '
             'the acceptable fill-color variation.', 'reconstruct', tolerance=0,
             required_questions=('tolerance',), scene_seed=9, cluster_id='legacy-tolerance-pair'),
    ]
