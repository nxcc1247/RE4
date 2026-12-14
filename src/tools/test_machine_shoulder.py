"""Exercise the installed shoulder camera, weapon-specific convergence and close-wall knife framing."""
import math
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as reg
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


def main(package, module):
    m = M(package, module)
    u = m.uc
    eye, target, body, skeleton = (P + 0x7000, P + 0x7020, P + 0xa4, P + 0x11000)
    m.ww(G + 0x28, 3)
    m.ww(G + 0x5020, 0x103)
    m.ww(G + 0x5028, 1200)
    m.wf(G + 0xa4, 1.)
    m.ww(MAIN + 0x113176c, 10)
    m.wq(MAIN + 0x1265a28, MAIN + 0x3270f0)
    m.ww(P + 0x114, 0x1010600)
    m.w(P + 9, bytes([32]))
    m.w(P + 0x11a, bytes([15]))
    m.wq(P + 0x108, skeleton)

    def vec(addr, xyz):
        m.w(addr, struct.pack('<3f', *xyz))

    def read(addr):
        return struct.unpack('<3f', u.mem_read(addr, 12))

    def call(name, *args):
        for i, arg in enumerate(args):
            u.reg_write(reg.UC_ARM64_REG_X0 + i, arg)
        u.reg_write(reg.UC_ARM64_REG_LR, STOP)
        u.emu_start(MAIN + MODDELTA + m.sym[name], STOP, count=20000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP
        return u.reg_read(reg.UC_ARM64_REG_W0)

    def sreg(i):
        return struct.unpack('<f', struct.pack('<I', u.reg_read(reg.UC_ARM64_REG_S0 + i)))[0]

    stick = [0., 0.]
    gyro = [0., 0.]

    def stick_input(uc, *_):
        axis = u.reg_read(reg.UC_ARM64_REG_W1)
        bits, = struct.unpack('<I', struct.pack('<f', stick[axis]))
        uc.reg_write(reg.UC_ARM64_REG_S0, bits)
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))

    def gyro_input(uc, *_):
        for i, delta in enumerate(gyro):
            m.wf(uc.reg_read(reg.UC_ARM64_REG_X1 + i), delta)
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))

    for name, callback in (('crm_aim_stick_axis', stick_input), ('crm_gyro_view_step', gyro_input)):
        address = MAIN + MODDELTA + m.sym[name]
        u.hook_add(UC_HOOK_CODE, callback, begin=address, end=address)
    wall_z = wall_x = None
    collision_calls = []

    def collide(uc, *_):
        collision_calls.append(wall_z)
        start = [sreg(i) for i in range(3)]
        end = [sreg(i) for i in range(3, 6)]
        contacts = [( (plane-start[axis])/(end[axis]-start[axis]), axis)
                    for axis,plane in ((0,wall_x),(2,wall_z))
                    if plane is not None and end[axis] < plane <= start[axis]]
        hit = bool(contacts)
        if hit:
            t, axis = min(contacts)
            normal = [0.,0.,0.]
            normal[axis] = 1.
            vec(uc.reg_read(reg.UC_ARM64_REG_X0), [a + t*(b-a) for a,b in zip(start,end)])
            vec(uc.reg_read(reg.UC_ARM64_REG_X1), normal)
        uc.reg_write(reg.UC_ARM64_REG_X0, int(hit))
        u.reg_write(reg.UC_ARM64_REG_PC, u.reg_read(reg.UC_ARM64_REG_LR))

    u.hook_add(UC_HOOK_CODE, collide, begin=MAIN + 0x10940, end=MAIN + 0x10940)

    def sight(yaw, pitch):
        return (math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch))

    def render(epoch, native_eye=(0., 1450., -1110.)):
        m.ww(MAIN + 0xb2c7e0, epoch)
        vec(eye, native_eye)
        vec(target, tuple(a+b for a,b in zip(native_eye,(100.,-170.,1110.))))
        assert call('crm_gun_return_view', MAIN, eye, target, eye, target, 0)
        origin = read(eye)
        ray = [t - a for t, a in zip(read(target), origin)]
        length = math.sqrt(sum(x * x for x in ray))
        return origin, [x / length for x in ray]

    # Held ordinary camera owners from the retail registrations: seven
    # handgun/magnum slots, two shotguns, both SMGs, Matilda and P.R.L.
    handlers = {**dict.fromkeys((1,2,3,4,5,6,15),0x31cc60), 7:0x3351a0, 8:0x3351a0,
                11:0x3270f0, 12:0x3270f0, 17:0x3452d0, 46:0x3212e0}
    roles = ((0,0), (2,0x1000), (2,0x80000000), *((actor,0x40000000) for actor in (0,2,3,4,5)))
    for slot, actor, flags in ((slot,actor,flags) for slot in handlers for actor,flags in roles):
        wall_z = -280.
        m.wq(MAIN + 0x1265a28, MAIN + handlers[slot])
        yaw, pitch = (.06, -.65)
        direction = sight(yaw, pitch)
        m.w(G + 0x5034, bytes([slot]))
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, flags)
        vec(body, (0., 0., 0.))
        m.wf(m.wstate + 0x28, pitch * 1.34)
        m.wf(m.wstate + 0x2c, 0.)
        m.ww(MAIN + 0xb2c7e0, 100)
        for i, c in enumerate(direction):
            m.wf(G + 0xa8 + 16 * i + 8, -c)
            m.wf(G + 0xa8 + 16 * i + 12, (0., 1500., -280.)[i])
        call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
        eyes = []
        for step in range(50):
            sign = 1. if step % 2 else -1.
            vec(skeleton + 4 * 0x1f0 + 0x80, (sign * 35., 1550. + sign * 30., sign * 25.))
            origin, ray = render(100 + step)
            assert math.dist(ray, direction) < .001 and origin[2] >= wall_z, (slot, actor, step, origin)
            if step >= 20:
                eyes.append(origin)
        assert max(math.dist(eyes[0], a) for a in eyes) < .1, (slot, actor, eyes[:2])
        # Sidestep into and back away from a corner. The eye clears both
        # planes in all ordinary rigs, including HUNK and Wesker variants.
        wall_x = -190.
        for step, x in enumerate((-45.,-75.,-50.,0.,45.,75.,50.,0.)):
            vec(body,(x,0.,0.))
            origin, ray = render(150+step)
            assert origin[0] >= wall_x-.1 and origin[2] >= wall_z-.1, (slot,actor,x,origin)
            assert math.dist(ray,direction) < .001
        wall_x = wall_z = None
        for step in range(58, 75):
            origin, ray = render(100 + step)
        vec(body, (83., 0., -75.))
        moved, ray = render(175)
        assert math.dist([b - a for a, b in zip(origin, moved)], (83., 0., -75.)) < .1
        for step, turn in enumerate([.025] * 5 + [-.025] * 10 + [.025] * 5):
            stick[0] = math.copysign(.5, turn)
            yaw += turn
            m.wf(P + 0xb4, yaw)
            # Native arm sway can change this field while the desired pitch
            # and the player's optical input stay unchanged.
            m.wf(P + 0x524, .045 * math.sin(.7 * step))
            origin, ray = render(176 + step)
            assert math.dist(ray, sight(yaw, pitch)) < .001, (slot, actor, step, ray)
            torso = [a - b for a, b in zip(read(body), origin)]
            torso[1] += 1450.
            flat = torso[0] * math.sin(yaw) + torso[2] * math.cos(yaw)
            depth = flat * math.cos(pitch) + torso[1] * math.sin(pitch)
            right = (-torso[0] * math.cos(yaw) + torso[2] * math.sin(yaw)) / depth
            up = (torso[1] * math.cos(pitch) - flat * math.sin(pitch)) / depth
            assert abs(right + .48) < .001 and abs(up + .075) < .001, (right, up)
        stick[0] = 0.
        gyro[:] = [.001, -.0015]
        for step in range(10):
            yaw += gyro[0]
            pitch += gyro[1]
            m.wf(P + 0xb4, yaw)
            m.wf(m.wstate + 0x28, pitch * 1.34)
            _, ray = render(196 + step)
            assert math.dist(ray, sight(yaw, pitch)) < .001
        gyro[:] = [0., 0.]

    m.wq(MAIN + 0x1265a28, MAIN + 0x3270f0)
    # Real village jetty captures. The same shoulder zoom has a different
    # parallax at the hillside, a nearby target, and a fresh draw after a hit.
    cases = (
        (2.3046341, -.9079607, (-994.118, 2019.54, 1251.75), (1017.261, .001, -562.217), 1),
        (2.6247997, -.8658936, (-710.991, 1712.17, 1788.155), (618.156, .002, -550.614), 1),
        (2.6248000, -.8658937, (154.513, 998.476, 925.243), (836.874, 825.076, -275.44), 2),
    )
    pose = MAIN + 0xb2cd20
    for case, (yaw, pitch, offset, hit, kind) in enumerate(cases):
        for actor, flags in ((0, 0), (2, 0x1000)):
            epoch = 2000 + 100 * case + 50 * actor
            m.ww(MAIN + 0xb2c7e0, epoch)
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, flags)
            m.w(G + 0x5034, bytes([11 + (case % 2)]))
            m.wq(pose, P)
            m.wq(pose + 8, m.gun)
            m.ww(pose + 0x10, 0x103)
            m.ww(pose + 0x14, 0)
            m.ww(pose + 0x18, 2)
            m.ww(pose + 0x1c, epoch)
            m.ww(pose + 0x2c, kind)
            vec(pose + 0x20, hit)
            vec(pose + 0xa0, (0., 0., 0.))
            vec(body, (0., 0., 0.))
            m.wf(m.wstate + 0x28, pitch * 1.34)
            for i, component in enumerate(sight(yaw, pitch)):
                m.wf(G + 0xa8 + 16*i + 8, -component)
                m.wf(G + 0xa8 + 16*i + 12, offset[i] + (1450. if i == 1 else 0.))
            call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
            previous = sight(yaw, pitch)
            for step in range(17):
                origin, ray = render(epoch + step)
                expected = [t - e for t, e in zip(hit, origin)]
                distance = math.sqrt(sum(a*a for a in expected))
                assert math.dist(ray, [a/distance for a in expected]) < .001, (case, actor, step)
                assert math.dist(previous, ray) < .13 and ray[1] < -.6, (case, actor, step)
                previous = ray
            last_yaw = math.atan2(ray[0], ray[2])
            last_pitch = math.asin(ray[1])
            # Moving the original enemy cannot move the camera. The player's
            # horizontal turn takes ownership and follows its actual increment.
            vec(pose + 0x20, (2000., 4000., 0.))
            _, ray = render(epoch + 17)
            assert math.dist(previous, ray) < .0001
            stick[0] = .7
            m.wf(P + 0xb4, yaw + .03)
            _, ray = render(epoch + 18)
            assert math.dist(ray, sight(last_yaw + .03, last_pitch)) < .001
            stick[0] = 0.
    # A pistol press from a clipped walking camera can start directly behind
    # the torso. Check its projection in the final picture, not just the boom.
    vec(body, (0., 0., 0.))
    vec(pose + 0xa0, (0., 0., 0.))
    m.ww(pose + 0x2c, 1)
    for case, (slot, back, side, pressed_x, pressed_z, pitch, distance_to_hit, keep_hit) in enumerate((
            (1, -800., None, 0., -740., 0., 2400., True), (2, -980., None, -75., -880., -.35, 2400., True),
            (3, -600., -180., -40., -520., 0., 2400., True), (4, None, -160., -18., -480., 0., 2400., True),
            # A longer walking boom can zoom forward even with the torso directly on its ray.
            (4, None, None, 0., -2000., 0., 3200., True), (1, -1900., None, 0., -1830., 0., 3200., True),
            (2, None, None, 0., -2000., -.35, 3200., False))):
        for role, (actor, flags) in enumerate(roles):
            wall_z, wall_x = back, side
            epoch = 14000 + 500*case + 50*role
            pressed = (pressed_x, 1450., pressed_z)
            axis = sight(0., pitch)
            hit = [a + distance_to_hit*b for a, b in zip(pressed, axis)]
            m.wq(MAIN + 0x1265a28, MAIN + handlers[slot])
            m.w(G + 0x5034, bytes([slot]))
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, flags)
            m.wf(m.wstate + 0x28, pitch*1.34)
            m.ww(MAIN + 0xb2c7e0, epoch)
            m.ww(pose + 0x1c, epoch)
            vec(pose + 0x20, hit)
            for i, component in enumerate(axis):
                m.wf(G + 0xa8 + 16*i + 8, -component)
                m.wf(G + 0xa8 + 16*i + 12, pressed[i])
            call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
            for step in range(36):
                if step == 18:
                    wall_z = wall_x = None
                origin, ray = render(epoch + step)
                towards_hit = [a - b for a, b in zip(hit, origin)]
                distance = math.hypot(*towards_hit)
                expected = [v/distance for v in towards_hit] if keep_hit else axis
                assert math.dist(ray, expected) < .001
                assert wall_z is None or origin[2] >= wall_z
                assert wall_x is None or origin[0] >= wall_x
                if step >= 10:
                    torso = [-origin[0], 1450. - origin[1], -origin[2]]
                    depth = sum(v*f for v, f in zip(torso, ray))
                    right = (torso[2]*ray[0] - torso[0]*ray[2])/math.hypot(ray[0], ray[2])
                    assert depth > 0 and -.72 < right/depth < -.18, (slot, actor, step, right/depth)
            prior_yaw = math.atan2(ray[0], ray[2])
            stick[0] = .7
            m.wf(P + 0xb4, .03)
            _, turned = render(epoch + 36)
            assert abs(math.atan2(turned[0], turned[2]) - prior_yaw - .03) < .001
            if back is None and side is None:
                # Return to the settled near-target ray with the gun held.
                # The foreground actor and the background need the same eye too.
                m.wf(P + 0xb4, 0.)
                render(epoch + 37)
                stick[0] = 0.
                for tick in range(38, 49):
                    returned_eye, returned_ray = render(epoch + tick)
                    assert math.dist(returned_ray, ray) < .001
                    assert math.dist(returned_eye, origin) < .1, (slot, actor, tick)
            stick[0] = 0.
    print('PASS centered and wall-clipped pistol draws leave the torso left and hand off to the stick')

    # Nearly identical captures on either side of the near-target cutoff
    # must not introduce an optical turn on one draw and none on the next.
    wall_z = -800.
    previous = None
    for index, hit_z in enumerate((4108., 4110., 4112.)):
        epoch = 17000 + 20*index
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.ww(pose + 0x1c, epoch)
        vec(pose + 0x20, (0., 1450., hit_z))
        m.wf(m.wstate + 0x28, 0.)
        for i, component in enumerate(sight(0., 0.)):
            m.wf(G + 0xa8 + 16*i + 8, -component)
            m.wf(G + 0xa8 + 16*i + 12, (0., 1450., -740.)[i])
        call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
        for step in range(15):
            _, ray = render(epoch + step)
        if previous is not None:
            assert math.dist(ray, previous) < .001
        previous = ray
    wall_z = None

    # The exact press from Leon looking at the typewriter. The stock
    # shoulder moves sideways by 304 world units. With that movement, a
    # parallel view misses the selected key and rotating the camera instead
    # leaves it looking across Leon and the barrel by up to 22 degrees.
    for slot in (1, 6, 7, 8, 11, 12):
        m.wq(MAIN + 0x1265a28, MAIN + handlers[slot])
        m.w(G + 0x503c, bytes([0]))
        m.ww(G + 0x78, 0)
        m.w(G + 0x5034, bytes([slot]))
        epoch = 4500 + 20*slot
        yaw, pitch = -.59606296, -.61698371
        ray = sight(yaw, pitch)
        offset = (755.27344, 1255.78906, -1626.84717)
        hit = (-720.445, 841.086, 548.534)
        m.ww(MAIN+0xb2c7e0,epoch)
        m.ww(pose+0x1c,epoch)
        m.ww(pose+0x2c,1)
        vec(pose+0x20,hit)
        m.wf(m.wstate+0x28,pitch*1.34)
        for i,component in enumerate(ray):
            m.wf(G+0xa8+16*i+8,-component)
            m.wf(G+0xa8+16*i+12,offset[i]+(1450. if i==1 else 0.))
        call('crm_gun_entry_seed', P, G, P+0x7100, MAIN)
        for step in range(17):
            origin, optical = render(epoch+step)
            target_ray = [b-a for a,b in zip(origin,hit)]
            length = math.hypot(*target_ray)
            if handlers[slot] != 0x3351a0:
                assert math.dist(optical,[x/length for x in target_ray]) < .001, (slot,step)
            assert math.dist(optical,ray) < .001
            assert abs(math.atan2(optical[0],optical[2])-m.rf(P+0xb4)) < .001
        assert math.dist(origin,(0.,1450.,0.)) < 1371.
        if handlers[slot] == 0x3351a0:
            # Fixed shoulder from the previous build even beside the shop table.
            assert math.dist(origin,(44.730,2238.346,-1119.558)) < .1, (slot,origin)
        # The first genuine right-stick sample takes over without a catch-up
        # turn. Releasing it holds that heading with the weapon still raised.
        stick[0] = .7
        m.wf(P+0xb4, yaw+.03)
        for tick in range(3):
            origin, optical = render(epoch+17+tick)
            assert math.dist(optical,sight(yaw+.03,pitch)) < .001
            stick[0] = 0.
        # A distant hit must not move the pistol/shotgun's settled shoulder
        # when the player looks up, level, or down. Compare the identical
        # sequence with and without a real pose contact.
        if slot not in (11,12):
            for distant_pitch in (-.85, .0, .65):
                direction = sight(yaw,distant_pitch)
                for i,component in enumerate(direction):
                    m.wf(G+0xa8+16*i+8,-component)
                paths = []
                for contact in (False, True):
                    base_epoch = epoch + 20 + 20*contact
                    m.ww(MAIN+0xb2c7e0,base_epoch)
                    m.ww(pose+0x1c,base_epoch)
                    m.ww(pose+0x2c,int(contact))
                    vec(pose+0x20,[offset[i]+(1450. if i==1 else 0.)+14000.*direction[i] for i in range(3)])
                    call('crm_gun_entry_seed', P, G, P+0x7100, MAIN)
                    paths.append([render(base_epoch+t) for t in range(15)])
                for a,b in zip(*paths):
                    assert math.dist(a[0],b[0]) < .01 and math.dist(a[1],b[1]) < .0001
    m.wq(MAIN + 0x1265a28, MAIN + 0x3270f0)
    # Early steering takes over the current shoulder trajectory without a jump.
    paths = []
    yaw, pitch, offset, hit, kind = cases[1]
    for steer in (False, True):
        epoch = 5000 + 500 * steer
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.ww(pose + 0x1c, epoch)
        m.ww(pose + 0x2c, kind)
        vec(pose + 0x20, hit)
        m.wf(m.wstate + 0x28, pitch * 1.34)
        for i, component in enumerate(sight(yaw, pitch)):
            m.wf(G + 0xa8 + 16*i + 8, -component)
            m.wf(G + 0xa8 + 16*i + 12, offset[i] + (1450. if i == 1 else 0.))
        call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
        path = []
        for step in range(15):
            if steer and step == 6:
                stick[0] = .7
                m.wf(P + 0xb4, yaw + .012)
            path.append(render(epoch + step))
            assert math.dist(render(epoch + step)[0], path[-1][0]) < .05
        paths.append(path)
        stick[0] = 0.
    assert math.dist(paths[0][6][0], paths[1][6][0]) < 35., (paths[0][6][0], paths[1][6][0])
    for i, (kind, target_offset) in enumerate(((0, (0., -700., 3000.)),
                                                (1, (0., 1450., -1800.)),
                                                (2, (1., 1430., 45.)))):
        # No hit, behind the actor, and inside the player shoulder, respectively.
        epoch = 3500 + 100 * i
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.ww(pose + 0x1c, epoch)
        m.ww(pose + 0x2c, kind)
        vec(pose + 0x20, target_offset)
        yaw, pitch = .1, -.5
        m.wf(m.wstate + 0x28, pitch * 1.34)
        for axis, component in enumerate(sight(yaw, pitch)):
            m.wf(G + 0xa8 + 16 * axis + 8, -component)
            m.wf(G + 0xa8 + 16 * axis + 12, (150., 1730., -910.)[axis])
        call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
        for step in range(16):
            _, ray = render(epoch + step)
            assert math.dist(ray, sight(yaw, pitch)) < .001, (kind, target_offset, ray)
    # Repeatedly raise/lower over the same ground, including the real target
    # beside a wall. Calculate each new press's actual hit from the last view;
    # retaining the shoulder angle while the free eye retreats misses badly.
    tr, pin, vertical = MAIN+0xb2cc40, MAIN+0xb2c740, MAIN+0xb2c800
    m.wq(tr, P)
    m.ww(tr+8, 0x103)
    m.wq(pin+8, P)
    m.ww(pin+4, 1)
    m.wq(vertical+8, P)
    m.ww(vertical+4, 1)
    for index in (0, 1):
        yaw, pitch, offset, initial_hit, kind = cases[index]
        free_eye = tuple(a + b for a, b in zip(offset, (0., 1450., 0.)))
        ray = sight(yaw, pitch)
        for cycle in range(3):
            epoch = 7000 + 1000*index + 100*cycle
            m.ww(MAIN+0xb2c7e0, epoch)
            m.ww(P+0x114, 0x1010600)
            m.wq(MAIN+0x124ec50, 0x10)
            m.ww(pose+0x1c, epoch)
            m.ww(pose+0x2c, kind)
            travel = (initial_hit[1]-free_eye[1])/ray[1]
            real_hit = [a + travel*b for a,b in zip(free_eye,ray)]
            assert math.dist(real_hit,initial_hit) < 1., (index, cycle, real_hit)
            vec(pose+0x20,real_hit)
            for axis, component in enumerate(ray):
                m.wf(G+0xa8+16*axis+8, -component)
                m.wf(G+0xa8+16*axis+12, free_eye[axis])
            call('crm_gun_entry_seed', P, G, P+0x7100, MAIN)
            for step in range(17):
                shoulder, ray = render(epoch + step)
            m.wq(MAIN+0x124ec50, 0)
            for step in range(78):
                if step == 65:
                    collision_calls.clear()
                m.ww(P+0x114, 0x1030600 if step < 8 else 0x10000)
                t = min(1., step/13.)
                released = [a+t*(b-a) for a,b in zip(shoulder,free_eye)]
                shown, ray = render(epoch + 17 + step,released)
                optical = [x-y for x,y in zip(real_hit,shown)]
                dist = math.sqrt(sum(x*x for x in optical))
                assert math.dist(ray,[a/dist for a in optical]) < .001, (index, cycle, step)
                assert math.dist(render(epoch + 17 + step,released)[0],shown) < .01
            assert math.dist(ray,sight(yaw,pitch)) < .0003
            assert abs(m.rf(pin+0x10)-yaw) < .0003, (index, cycle, m.rf(pin+0x10))
            assert not collision_calls, (index, cycle, len(collision_calls))
            # Native Chase has finally reached this eye and ray. Verify it
            # owns the next frame, without a hidden permanent display clamp.
            vec(eye,free_eye)
            vec(target,[a + 3000.*b for a,b in zip(free_eye,ray)])
            m.ww(MAIN+0xb2c7e0,epoch+95)
            assert call('crm_gun_return_view',MAIN,eye,target,eye,target,0)
            m.ww(MAIN+0xb2c7e0,epoch+96)
            assert not call('crm_gun_return_view',MAIN,eye,target,eye,target,0)
    # Right-side village wall, recorded with Wep02. Run both game capture
    # calls and the intervening camera release. Only room intersections are
    # supplied by the fixture; the pose target is read back from the binary.
    for got, pointer in ((0xb25d78, MAIN+0xb1ae08), (0xb25d88, MAIN+0x113b398),
                         (0xb25da0, MAIN+0xb1ae10), (0xb25dd0, MAIN+0x11c7d68),
                         (0xb25da8, MAIN+0x124ec40), (0xb25e00, P+0x3000),
                         (0xb25e30, P+0x3000), (0xb24f00, MAIN+MODDELTA+m.sym['crm_atan2f'])):
        m.wq(MAIN+got, pointer)
    m.wq(MAIN+0xb1ae10, P+0x800)
    m.wq(MAIN+0x1265a28, MAIN+0x31cc60)
    m.w(G+0x5034, bytes([2]))
    first_wall = (-82.30, 1359.92, -511.73)
    second_wall = (112.62, 1440.63, -775.58)
    hits = []

    def wall_query(uc, *_):
        start = read(uc.reg_read(reg.UC_ARM64_REG_X0))
        dest = uc.reg_read(reg.UC_ARM64_REG_X1)
        d = [b-a for a,b in zip(start, read(dest))]
        nx, nz = first_wall[2]-second_wall[2], second_wall[0]-first_wall[0]
        t = (nx*(first_wall[0]-start[0]) + nz*(first_wall[2]-start[2]))/(nx*d[0]+nz*d[2])
        if scenario == 'recorded grip':
            t = math.dist(start, recorded_hit)/math.hypot(*d)
        elif scenario == 'slope':
            # Terrain at the last observed Ada laser mark, rising toward the tree.
            nx, ny, nz = -.5, 1., -.2
            t = sum(a*(b-c) for a,b,c in zip((nx,ny,nz),slope_mark,start))/(nx*d[0]+ny*d[1]+nz*d[2])
        elif scenario == 'table':
            t = (first_wall[1]-start[1])/d[1]
        if not 0. < t < 1.:
            uc.reg_write(reg.UC_ARM64_REG_X0, 0)
            uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
            return
        point = [a+t*b for a,b in zip(start,d)]
        kind = 1
        if scenario == 'recorded grip' and gap and i == 2:
            uc.reg_write(reg.UC_ARM64_REG_X0,0)
            uc.reg_write(reg.UC_ARM64_REG_PC,uc.reg_read(reg.UC_ARM64_REG_LR))
            return
        if scenario == 'enemy' and hits:
            kind = 2
            m.wq(uc.reg_read(reg.UC_ARM64_REG_X4), P+0x13000)
        if scenario == 'new cover' and len(hits) == 3:
            point = [a+.8*t*b for a,b in zip(start,d)]
        hits.append(point)
        vec(dest, point)
        uc.reg_write(reg.UC_ARM64_REG_X0, kind)
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))

    query_hook = u.hook_add(UC_HOOK_CODE, wall_query, begin=MAIN+0x1d1980, end=MAIN+0x1d1980)

    def press(tick, origin, wall):
        m.ww(MAIN+0xb2c7e0, tick)
        length = math.dist(origin, wall)
        for axis in range(3):
            m.wf(G+0xa8+16*axis+8, (origin[axis]-wall[axis])/length)
            m.wf(G+0xa8+16*axis+12, origin[axis])
        vec(G+0x14c, origin)
        vec(G+0x158, wall)
        call('crm_remember_aim_entry', MAIN)
        m.wq(MAIN+0x124ec50, 16)
        u.reg_write(reg.UC_ARM64_REG_X0, P)
        u.reg_write(reg.UC_ARM64_REG_X1, G)
        u.reg_write(reg.UC_ARM64_REG_LR, STOP)
        u.emu_start(MAIN+0x3b3c64, STOP, count=30000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP and int.from_bytes(u.mem_read(pose,8),'little') == P
        return read(pose+0x20)

    scenarios = ['rapid', 'right stick', 'gyro', 'enemy', 'new cover', 'settled', 'new room', 'table']
    profiles = [(scenario, 0, 0) for scenario in scenarios]
    profiles += [('rapid', actor, flags) for actor, flags in roles[1:]]
    for index, (scenario, actor, flags) in enumerate(profiles):
        epoch = 11000 + 100*index
        hits.clear()
        m.w(G+0x503c,bytes([actor]))
        m.ww(G+0x78,flags)
        vec(body,(0.,0.,0.))
        m.ww(G+0x5020,0x100)
        m.ww(P+0x114,0x10000)
        assert math.dist(press(epoch,(1854.32,1963.76,1713.67),first_wall),first_wall) < .1
        m.ww(P+0x114,0x1010600)
        for step in range(12):
            render(epoch+step)
        m.wq(MAIN+0x124ec50,0)
        m.ww(P+0x114,0x20000)
        for step in range(12,20):
            render(epoch+step)
        if scenario == 'new room':
            m.ww(G+0x5020,0x101)
        if scenario == 'right stick':
            stick[0] = .7
        if scenario == 'gyro':
            gyro[0] = .01
        selected = (second_wall[0],first_wall[1],second_wall[2]) if scenario == 'table' else second_wall
        result = press(epoch + (70 if scenario == 'settled' else 20), (1234.,1791.,516.),selected)
        expected = first_wall if scenario == 'rapid' else selected
        assert math.dist(result, expected) < .1, (scenario, result, expected, hits)
        if scenario in ('settled','new room','right stick','gyro'):
            assert abs(m.rf(P+0xb4)-math.atan2(selected[0]-1234., selected[2]-516.)) < .001
        stick[0] = 0.
        gyro[0] = 0.
        if scenario == 'rapid':
            m.ww(P+0x114,0x1010600)
            for step in range(20,32):
                render(epoch+step)
            m.wq(MAIN+0x124ec50,0)
            m.ww(P+0x114,0x20000)
            for step in range(32,40):
                render(epoch+step)
            assert math.dist(press(epoch+40,(1234.,1791.,516.),second_wall), first_wall) < .1
    # Ada at the tree in 0x502. Compare the projection at the same phase of
    # each draw, independently of the real walking-to-aim zoom on the first.
    scenario = 'slope'
    slope_mark = (902.633,954.092,989.063)
    walk_eye = (-2019.449,2462.846,-482.480)
    walk_ray = (.833143,-.442170,.332202)
    lower_eye = (-1221.445,2061.428,126.023)
    def projected_x(point, origin, ray):
        delta = [a-b for a,b in zip(point,origin)]
        depth = sum(a*b for a,b in zip(delta,ray))
        right = (delta[2]*ray[0]-delta[0]*ray[2])/math.hypot(ray[0],ray[2])
        return .5 + right/(depth*2*16/9*math.tan(math.radians(22.5)))
    for actor, flags in ((2,0x80000000),(2,0x1000),(0,0)):
        m.w(G+0x503c,bytes([actor]))
        m.ww(G+0x78,flags)
        m.w(G+0x5034,bytes([4]))
        m.ww(G+0x5020,0x502)
        positions = []
        for cycle in range(3):
            epoch = 18000+38*cycle
            m.ww(P+0x114,0x20000 if cycle else 0x10000)
            m.wq(MAIN+0x124ec50,0)
            mark = press(epoch, lower_eye if cycle else walk_eye, slope_mark if cycle else
                         tuple(a+5000*b for a,b in zip(walk_eye,walk_ray)))
            m.ww(P+0x114,0x1010600)
            for step in range(30):
                origin, ray = render(epoch+step)
                if step >= 20:
                    assert abs(projected_x(mark,origin,ray)-.5) < .003
            positions.append(projected_x((50.,1535.,-7.),origin,ray))
            m.ww(P+0x114,0x20000)
            m.wq(MAIN+0x124ec50,0)
            for step in range(30,38):
                render(epoch+step, lower_eye)
        assert max(positions) < .38 and max(positions)-min(positions) < .02, (actor,positions)
    # Five consecutive presses recorded in Ada's forest. The visible heading
    # moved 16 degrees even though the last four hits lay almost on top of
    # each other. Replay the captures and each weapon's native pending turn.
    scenario = 'recorded grip'
    presses = (
        ((-1565.44,1960.31,-570.69), (1040.03,1117.27,616.18), 10,2),
        ((-1306.94,1885.95,-75.12), (1022.59,1126.93,709.10), 9,3),
        ((-1285.92,1900.07,165.83), (1021.65,1127.62,712.50), 9,5),
        ((-1265.46,1917.44,302.45), (1020.88,1127.99,712.92), 16,4),
        ((-1229.17,1933.26,384.26), (1020.77,1128.68,714.57), 21,1),
    )
    for slot,handler,gap in ((4,0x31cc60,False),(7,0x3351a0,False),(7,0x3351a0,True),
                             (8,0x3351a0,False),(11,0x3270f0,False),(17,0x3452d0,False)):
        m.w(G+0x503c,bytes([2]))
        m.ww(G+0x78,0x1000)
        m.w(G+0x5034,bytes([slot]))
        m.wq(MAIN+0x1265a28,MAIN+handler)
        epoch = 30000+slot*500
        for i,(origin,recorded_hit,hold,release) in enumerate(presses):
            m.ww(P+0x114,0x20000 if i else 0x10000)
            m.wq(MAIN+0x124ec50,0)
            goal = press(epoch,origin,recorded_hit)
            heading = m.rf(P+0xb4)
            missed = gap and i == 2
            if missed:
                assert abs(heading-math.atan2(recorded_hit[0]-origin[0],recorded_hit[2]-origin[2])) < .001
            else:
                assert math.dist(goal,recorded_hit) < .2
            lateral = goal[0]*math.cos(heading)-goal[2]*math.sin(heading)
            if slot == 4:
                # Ada's actual chest and physical beam at the end of the
                # first raise. Hold that same grip fixed and run the native
                # chest solver against each new mark in body coordinates.
                muzzle = (-123.708,1342.304,224.823)
                direction = (-.0025,-.2221,.975)
                scratch = P+0x18000
                vec(scratch,muzzle)
                vec(scratch+16,[a+50000.*b for a,b in zip(muzzle,direction)])
                vec(scratch+32,(2.632,1144.334,-.946))
                vec(scratch+48,(lateral,goal[1],goal[0]*math.sin(heading)+goal[2]*math.cos(heading)))
                for arg in range(4):
                    u.reg_write(reg.UC_ARM64_REG_X0+arg,scratch+16*arg)
                u.reg_write(reg.UC_ARM64_REG_W5,0)
                u.reg_write(reg.UC_ARM64_REG_LR,STOP)
                u.emu_start(MAIN+0x51ea14,STOP,count=1000)
                assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP and u.reg_read(reg.UC_ARM64_REG_W0) == 1
                q = struct.unpack('<4f',u.reg_read(reg.UC_ARM64_REG_Q17).to_bytes(16,'little'))
                twist = math.degrees(2*math.acos(min(1.,abs(q[3]))))
                assert twist < 2., (i,'additional chest rotation',twist)
            if not i:
                first_side = lateral
            assert missed or abs(lateral-first_side) < .25, (slot,i,lateral,first_side)
            m.ww(P+0x114,0x600)
            if slot == 17:
                call('crm_matilda_draw_pitch', MAIN, P, P+0x3000)
                assert abs(m.rf(P+0xb4)-heading) < .001
            else:
                call('crm_native_draw_turn', MAIN, P)
                assert abs(sreg(0)) < .001, ('second native turn',slot,i,sreg(0))
            for step in range(hold):
                if step == 3: m.ww(P+0x114,0x1010600)
                render(epoch+step)
            m.ww(P+0x114,0x20000)
            m.wq(MAIN+0x124ec50,0)
            for step in range(hold,hold+release):
                render(epoch+step,origin)
            epoch += hold+release
    u.hook_del(query_hook)
    print('PASS repeated wall draws, Ada shotgun and Blacktail grip, other shoulder guns, manual input and cover')
    # Both retail bone list layouts. Use the actual camera hooks through
    # press/idle/attack instead of calling the clearance helper directly.
    wall_z = -280.
    wall_x = -190.
    for compact, actor, flags in ((32,0,0),(0,2,0x1000),(32,2,0x80000000),(0,4,0x40000000)):
        m.w(G+0x503c,bytes([actor]))
        m.ww(G+0x78,flags)
        m.w(P+9,bytes([compact]))
        m.wq(P+0x108,skeleton)
        part = skeleton
        for index in range(4):
            next_part = part + (0x1f0 if compact else 0x290)
            m.wq(part+0x108,next_part)
            part = next_part
        m.wq(MAIN + 0x124ec50,0x800)
        epoch = 12000 + 200 * actor + 20*compact
        m.ww(MAIN+0xb2c7e0,epoch)
        m.ww(P+0x114,0xb00)
        vec(body,(0.,0.,0.))
        base_head = (50.,1610.,35.)
        vec(part+0x80,base_head)
        pitch, yaw = -.65, .06
        for axis,component in enumerate(sight(yaw,pitch)):
            m.wf(G+0xa8+16*axis+8,-component)
            m.wf(G+0xa8+16*axis+12,(0.,1550.,-375.)[axis])
        u.reg_write(reg.UC_ARM64_REG_S0,0)
        call('crm_knife_body_seed', MAIN, P)
        knife_stage = []
        for step in range(55):
            phase = 0 if step < 10 else 1 if step < 30 or step >= 43 else 2
            m.ww(P+0x114,0xb00 + (phase<<16))
            m.ww(MAIN+0xb2c7e0,epoch+step)
            shake = 28. if step % 2 and step < 25 else 0.
            root_x = 22. if 34 <= step < 38 else 0.
            vec(body,(root_x,0.,0.))
            vec(part+0x80,(root_x+base_head[0]+shake, base_head[1]+shake, base_head[2]-shake))
            vec(eye,(0.,1450.,-750.))
            vec(target,(0.,450.,850.))
            assert call('crm_knife_draw_view', MAIN, eye, target)
            origin = read(eye)
            shown = [a-b for a,b in zip(read(target),origin)]
            ray_length = math.sqrt(sum(x*x for x in shown))
            assert math.dist([x/ray_length for x in shown],sight(yaw,pitch)) < .001
            assert origin[0] >= wall_x-.1 and origin[2] >= wall_z-.1
            knife_stage.append(origin)
        assert math.dist(knife_stage[20],knife_stage[21]) < .1
        assert math.dist(knife_stage[29],knife_stage[30]) < 12., compact
        assert math.dist(knife_stage[42],knife_stage[43]) < 12., compact
        assert math.dist(knife_stage[29],knife_stage[42]) > 20., compact
        assert math.dist(knife_stage[29],knife_stage[-1]) < .1
        # When released from ready at the corner, the first return frame is
        # still the picture seen before the button was released.
        m.wq(MAIN + 0x124ec50, 0)
        m.ww(P+0x114,0x1030b00)
        sheath = []
        for step in range(8):
            m.ww(MAIN+0xb2c7e0, epoch+55+step)
            vec(eye,(0.,1450.,-750.))
            vec(target,(0.,450.,850.))
            assert call('crm_knife_sheath_view', MAIN, eye, target)
            origin=read(eye)
            sheath.append(origin)
            assert origin[0] >= wall_x-.1 and origin[2] >= wall_z-.1
        assert math.dist(sheath[0],knife_stage[-1]) < .1
        assert math.dist(sheath[0],sheath[1]) < 2.
        assert math.dist(sheath[0],sheath[-1]) > 20.
    # A settled scope uses its own sight, including the native breathing
    # angle and zoom. The shoulder patch must leave the entire render copy
    # alone on the bolt action, semiauto and all rocket-launcher variants.
    wall_z = wall_x = None
    camera = P + 0x16000
    m.w(MAIN+0x113176c, bytes([16]))
    m.wq(MAIN+0x124ec50, 0x10)
    m.ww(P+0x114, 0x1010600)
    for slot, handler, variants in ((9,0x332cc0,(0,1)),(10,0x332cc0,(0,1)),(13,0x333df0,(0,1,2))):
        for variant in variants:
            m.w(G+0x5034,bytes([slot,variant]))
            m.wq(MAIN+0x1265a28,MAIN+handler)
            for tick in range(24):
                yaw = -.7+.008*math.sin(.12*tick)
                pitch = -.36+.003*math.cos(.19*tick)
                origin = (260., 1580., -200.)
                axis = sight(yaw,pitch)
                vec(camera+0xa4,origin)
                vec(camera+0xb0,[a+3000.*b for a,b in zip(origin,axis)])
                m.wf(camera+0xbc,.002*math.sin(.14*tick))
                m.wf(camera+0xc0,20.+.5*math.cos(.13*tick))
                data = bytes(u.mem_read(camera,0xf8))
                call('crm_display_hook',camera,camera,0xf8,MAIN+0xfe24)
                assert bytes(u.mem_read(camera,0xf8)) == data, (slot,variant,tick)
    print('PASS shoulder slots, close tabletop parallax and steering, close-wall knife transitions, and native scope breathing')

if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
