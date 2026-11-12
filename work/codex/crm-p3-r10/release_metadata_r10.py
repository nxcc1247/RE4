from prepare_workspace import BUNDLE,read

previous=read(BUNDLE/'manifest.json')
FEATURES=list(previous['features'])
LIMITS=list(previous['limits'])
CONTROLS=dict(previous['controls'])
