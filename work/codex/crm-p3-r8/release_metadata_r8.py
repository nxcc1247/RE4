from pathlib import Path
import json

previous=json.loads((Path(__file__).parent.parent/'crm-p3-r7/release-manifest.json').read_bytes())
FEATURES=[f for f in previous['features'] if not f.startswith(('Walking toward the camera','The default controller route','A small free-aim dot','Continuous native lowering-to-free camera handoff','Lowering a weapon blends'))]+[
    'Free sprint preserves manual camera yaw at all durations. Only the physical R action commands a manual rear turn in its two applicable layouts.',
    'The displayed free-camera sightline supplies the starting target for the supported gun and the shoulder view. Subsequent native stick and gyro changes take effect.',
    'Manual right-stick takeover during a gun release continues from the last visible angle while the camera position and field of view finish easing.',
    'The game’s native HUD and laser own the display throughout ordinary walking, sprint, reload and aim.',
]
LIMITS=[s for s in previous['limits'] if not s.startswith(('Tested contact profiles','Real gameplay feedback','The preview profiles'))]+[
    'Eye-to-weapon parallax, the original weapon elevation range and collision still apply. Very close obstructions use a forward sightline and the game resolves the actual muzzle impact. Native target assist, alternate aim modes and scoped rifles retain their own targeting.',
]
CONTROLS=dict(previous['controls'])
CONTROLS.pop('reticle',None)
CONTROLS.pop('auto_movement',None)
CONTROLS['auto_camera']='Sprint toward or across the camera maintains the selected view. Use the right stick to look, or tap R to turn behind Leon in the supported layouts.'
CONTROLS['aim_entry']='A supported gun raise takes its initial aim from the currently displayed camera direction, within native movement limits. The native laser displays while aiming.'
