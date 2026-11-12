from prepare_workspace import BUNDLE,read

old=read(BUNDLE/'manifest.json')
FEATURES=old['features']+[
    'The raised hand, visible muzzle, native laser and camera use a consistent sightline during weapon entry, including nearby shotgun targets.'
]
CONTROLS=dict(old['controls'])
LIMITS=[item for item in old['limits'] if not item.startswith('Eye-to-weapon parallax')]+[
    'The native laser visibility threshold and muzzle collision still apply at point-blank range. A contact behind the body uses the original blocked aim. Native spread, scoped and scripted weapons keep their own behavior.',
]
