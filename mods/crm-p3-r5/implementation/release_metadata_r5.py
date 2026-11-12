"""R5 intended release behavior; verification flags are assigned separately."""
FEATURES = [
    'Continuous 360-degree camera-relative analog movement and proportional magnitude retained',
    'Faster time-scaled ordinary movement turning reduces lag during abrupt reversals and rapid continuous stick rotation',
    'Ordinary walk/run faces movement; held aim faces the view with native upper-body aiming and reload',
    'Accepted free-camera collision preserves the commanded view vector while retaining the native collision-safe Eye',
    'Temporary inventory, interaction and supported aim returns retain the prior accepted view; camera resumes ease before native collision',
    'Walk toward camera never auto-recenters; L3 sprint toward camera starts a shortest-arc turn after 1 second',
    'Automatic turn keeps world movement stable for unchanged left stick; deliberate steering and manual camera input release the frozen movement reference',
    'Brief valid-input gaps hold automatic movement reference for at most 8 input attempts; hard gameplay changes reset it',
    'B reload while walking or sprinting retains ordinary framing when aim is not held; native ammunition and timing preserved',
    'Tiny center dot at ordinary idle/walk only; aiming retains the native laser and hides the additional white dot',
    'R4 gyro, raised framing, body-relative pitch orbit, vertical release-hold, lower-body locomotion and heel-support behavior retained',
]
LIMITS = [
    'Offline instruction execution and synthetic geometry are not real-room, controller scheduling, GPU or hardware acceptance',
    'Native collision-safe camera positions are retained; nearby walls can still bring the camera inward and crop the character',
    'The video 6-8 second framing issue does not justify a large framing change; no guarantee of full-body visibility at all wall/pitch combinations',
    'Ordinary center dot is a visual reference, not a muzzle or bullet impact guarantee; supported aiming uses the native laser',
    'Moving aim/reload remains limited to shared standard-gun handlers; scopes, knives and special actions keep native behavior',
    'Lower-body resource validation covers Leon PL00/WEP04 primary context; other costumes/weapons and shoe-mesh contact need hardware checks',
    'Temporary-view persistence is bounded by explicit gameplay classification and identity checks; special camera scenes retain native control',
    'Static padding and writable-state audits are bounded and cannot exclude arbitrary unknown computed targets',
]
CONTROLS = {
    'movement':'360-degree left stick, proportional speed; ordinary walk/run faces movement direction',
    'reload':'B, including unheld walking and sprinting; menu B keeps native back/cancel',
    'sprint':'Press L3 while moving; center left stick to stop',
    'auto_camera':'No auto turn during ordinary walking; 1 second of sprint toward camera starts the turn',
    'manual_camera':'Right stick takes priority; up/down angle holds on release',
    'auto_movement':'Unchanged stick keeps world heading; deliberate steering adopts the current screen direction',
    'reticle':'Tiny dot at ordinary idle/walk; hidden during aiming, sprinting, reload and invalid gameplay states',
}
