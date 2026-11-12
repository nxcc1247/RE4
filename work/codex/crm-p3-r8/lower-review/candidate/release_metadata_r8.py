from pathlib import Path
import json

previous=json.loads((Path(r'D:\RE4\work\codex\crm-p3-r7\release-manifest.json')).read_bytes())
FEATURES=[f for f in previous['features'] if not f.startswith(('Walking toward the camera','The default controller route','A small free-aim dot'))]+[
    'Free sprint preserves manual camera yaw at all durations. Only the physical R action commands a manual rear turn in its two applicable layouts.',
    'Free look enters supported gun aim using the current camera sightline. Right-stick takeover during lowering continues from the last visible pose.',
    'The game’s native HUD and laser own the display throughout ordinary walking, sprint, reload and aim.',
]
LIMITS=[s for s in previous['limits'] if not s.startswith(('Tested contact profiles','Real gameplay feedback','The preview profiles'))]
CONTROLS=dict(previous['controls'])
CONTROLS.pop('reticle',None)
CONTROLS.pop('auto_movement',None)
CONTROLS['auto_camera']='Sprint toward or across the camera maintains the selected view. Use the right stick to look, or tap R to turn behind Leon in the supported layouts.'
CONTROLS['aim_entry']='A supported gun raise takes its initial aim from the currently displayed camera direction, within native movement limits. The native laser displays while aiming.'
