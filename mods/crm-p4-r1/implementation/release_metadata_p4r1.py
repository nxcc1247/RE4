from prepare_workspace import BUNDLE,read

previous=read(BUNDLE/'manifest.json')
FEATURES=list(previous['features'])
LIMITS=list(previous['limits'])
CONTROLS=dict(previous['controls'])
FEATURES.extend([
    'Supported handguns blend the native hand and weapon motion through the raise and ready clips.',
    'Leon uses a slightly higher TMP-style view for supported gun aiming. The normal collision solve still places the eye.',
    'A fresh six-axis sample during a supported gun raise updates the world target and the displayed view from the same sample.',
    'After a same-room melee, player reaction or door interaction with right-stick activity, manual control resumes from the last displayed action pose.',
    'Drawing the knife takes the initial direction from the last visible camera and carries it into the native knife motion and strike.',
])
LIMITS.append('The knife keeps its native pitch limits, reach, damage and hit segments. The physical acceptance run targets Leon.')
CONTROLS['knife_entry']='Look toward the intended target before drawing the knife. Its native attack still operates at melee range.'
