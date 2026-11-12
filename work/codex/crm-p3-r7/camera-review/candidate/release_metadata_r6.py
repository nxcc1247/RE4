"""Player-facing behavior of the R6 four-module release."""

FEATURES = [
    'Continuous camera-relative left-stick motion, proportional speed, responsive turning and native gyro aiming.',
    'Free-camera yaw and pitch share a radial response. Shallow diagonals survive the original per-axis filtering on supported physical stick routes.',
    'Inventory, pickups and ordinary interactions retain the previous view. Known fence vaults carry the free framing through the action while the original collision solver places the camera.',
    'Lowering a weapon blends from its actual last view toward Leon’s back and the previous standing pitch. Deliberate right-stick input immediately takes control.',
    'A transient physical Y action in free gameplay keeps its camera ownership. Genuine firing, menus, interactions and scripted scenes follow the native paths.',
    'Walking toward the camera permits a front view. One second of sprint starts the rear orbit. An unchanged left-stick command keeps its world heading during recenter, including brief valid gaps and moving reloads.',
    'In Ashley-on-R layouts, an R press immediately begins a rapid rear orbit. R3 calls Ashley via the original handler.',
    'Supported shotgun, machinegun and knife ready states add analog aim movement. Both gun families can move through their native held reload and original ammunition event.',
    'B supports unheld walking and sprint reload in ordinary framing. L3 starts sprint. Lower-body locomotion, heel support and the raised free-camera orbit carry forward.',
    'A small free-aim dot projects the forecast first native laser contact for five verified weapon classes while standing and for WEP04 during predictable, level walking. Aiming uses the original laser.',
]
LIMITS = [
    'Instruction-level tests use the original game and analytic scene fixtures. Real rooms, visible animation, hardware scheduling, display and controller feel require Switch acceptance.',
    'Native wall and head clearance can bring the camera inward and crop Leon. Rail-vault framing is restricted to the identified rail action, cameras and same-room player identity.',
    'A missing, stale or alternate raw right-stick source uses the native mapped channel. Scripted cameras retain their original controls.',
    'The preview profiles cover WEP01/02/04/07/11 with the verified Leon rig and neutral native 30/60 Hz timing. The point hides when input, geometry, target stability or first-beam agreement does not support a reliable forecast. Subsequent recoil, muzzle sway and future target movement are independent.',
    'The sniper, scopes, special weapons, knife strikes and scripted actions continue through native dispatch. The added motion is limited to verified gun and knife states.',
    'Heel support over analytic terrain and the original lower-body resources cannot establish shoe-mesh contact in every costume, room or stair.',
    'Static padding and writable-state checks cover explicit, bounded references. They do not observe every indirect target or real console schedule.',
]
CONTROLS = {
    'movement': 'Left stick: all angles, proportional speed; in ordinary play Leon faces movement, while supported aim faces the view.',
    'manual_camera': 'Right stick: radial center deadzone 8/63, one smooth response for both axes, native pitch inversion. Release holds pitch. Manual input takes priority over automatic camera motion.',
    'rear_camera': 'In the two layouts where R originally called Ashley, tap R to center behind Leon and tap R3 to call Ashley. The layout with R-to-aim keeps its button mapping.',
    'auto_camera': 'Front-facing walk keeps the free view. A continuous sprint toward the camera starts turning behind after one second.',
    'auto_movement': 'An unchanged left stick retains the world heading during automatic turns. Steer deliberately or use the right stick to adopt the current screen direction.',
    'sprint': 'Press L3 while moving. Center the left stick to stop.',
    'reload': 'B supports ordinary walking and sprint reload. In gun-ready state the original weapon animation transfers ammunition. Native menu B returns.',
    'reticle': 'The small free-aim cue forecasts the first laser on supported contacts. It hides during aim, sprint, reload, scope, unsupported states or ambiguous hits.',
}
