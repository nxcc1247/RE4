from pathlib import Path
import json

base = json.loads((Path(__file__).resolve().parent.parent/'crm-p3-r6/release-manifest.json').read_bytes())
FEATURES = [f for f in base['features'] if not f.startswith('A small free-aim dot')] + [
    'Continuous native lowering-to-free camera handoff for quick aim-release sequences.',
    'The default controller route can display the Punisher pre-aim cue. A white point marks a supported first native laser contact. A small outlined marker shows the current gun direction when a precise hit cannot be predicted.',
]
CONTROLS = dict(base['controls'])
CONTROLS['reticle']='An edged white point represents a reliable first-laser contact. A small ring represents current gun direction. Aim, sprint, reload, menus and unsupported weapons hide both.'
LIMITS = [v for v in base['limits'] if not v.startswith('The preview profiles')] + [
    'Tested contact profiles: WEP01/02/04/07/11 with the supported Leon model. Clothing, equipment, scope and special camera states retain their original behavior. A ring expresses direction only. Later muzzle sway, recoil and target movement can change the visible native laser.',
    'Real gameplay feedback is pending for lowering and cue contrast. The slope/foot implementation is the installed R6 implementation.',
]
