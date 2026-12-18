"""Bind-pose world positions of the GTA VI body skeletons (from the .#ft dumps) and the CS2 Phoenix skeleton
(from the glTF summary); writes gta_skeleton_<body>.txt, and a CS2->GTA bone map with proportion numbers."""
import json, collections
import numpy as np

def qm(q):
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])

def gta_world(path):
    sk = json.load(open(path))[0]['skeleton']['bones']
    W = []
    for b in sk:
        m = np.eye(4); m[:3, :3] = qm(b['rot']) * np.array(b['scale']); m[:3, 3] = b['pos']
        W.append(m if b['parent'] < 0 else W[b['parent']] @ m)
    return sk, {b['name']: W[i][:3, 3] for i, b in enumerate(sk)}

MAP = [  # CS2 bone -> GTA VI bone (by role)
    ('root_motion', 'SKEL_ROOT'), ('pelvis', 'SKEL_Pelvis'),
    ('spine_0', 'SKEL_Spine0'), ('spine_1', 'SKEL_Spine2'), ('spine_2', 'SKEL_Spine4'), ('spine_3', 'SKEL_Spine6'),
    ('neck_0', 'SKEL_Neck0'), ('head_0_TWIST', 'SKEL_Neck2'), ('head_0', 'SKEL_Head'),
    ('clavicle_L', 'SKEL_L_Clavicle'), ('arm_upper_L', 'SKEL_L_UpperArm'), ('arm_lower_L', 'SKEL_L_Forearm'), ('hand_L', 'SKEL_L_Hand'),
    ('clavicle_R', 'SKEL_R_Clavicle'), ('arm_upper_R', 'SKEL_R_UpperArm'), ('arm_lower_R', 'SKEL_R_Forearm'), ('hand_R', 'SKEL_R_Hand'),
    ('leg_upper_L', 'SKEL_L_Thigh'), ('leg_lower_L', 'SKEL_L_Calf'), ('ankle_L', 'SKEL_L_Foot'), ('ball_L', 'SKEL_L_Toe0'),
    ('leg_upper_R', 'SKEL_R_Thigh'), ('leg_lower_R', 'SKEL_R_Calf'), ('ankle_R', 'SKEL_R_Foot'), ('ball_R', 'SKEL_R_Toe0'),
    ('finger_thumb_0_L', 'SKEL_L_Finger00'), ('finger_thumb_1_L', 'SKEL_L_Finger01'), ('finger_thumb_2_L', 'SKEL_L_Finger02'),
    ('finger_index_0_L', 'SKEL_L_Finger10'), ('finger_index_1_L', 'SKEL_L_Finger11'), ('finger_index_2_L', 'SKEL_L_Finger12'),
    ('finger_middle_0_L', 'SKEL_L_Finger20'), ('finger_middle_1_L', 'SKEL_L_Finger21'), ('finger_middle_2_L', 'SKEL_L_Finger22'),
    ('finger_ring_0_L', 'SKEL_L_Finger30'), ('finger_ring_1_L', 'SKEL_L_Finger31'), ('finger_ring_2_L', 'SKEL_L_Finger32'),
    ('finger_pinky_0_L', 'SKEL_L_Finger40'), ('finger_pinky_1_L', 'SKEL_L_Finger41'), ('finger_pinky_2_L', 'SKEL_L_Finger42'),
    ('arm_upper_L_TWIST', 'RB_L_Shoulder02'), ('arm_upper_L_TWIST1', 'RB_L_Shoulder03'),
    ('arm_lower_L_TWIST', 'RB_L_Wrist02'), ('arm_lower_L_TWIST1', 'RB_L_Wrist01'),
    ('leg_upper_L_TWIST', 'RB_L_Thigh02'), ('leg_upper_L_TWIST1', 'RB_L_Thigh03'),
    ('scapula_L', 'SKEL_L_Scapula'), ('scapula_R', 'SKEL_R_Scapula'),
    ('wpn', 'PH_R_Hand'),
]

def main():
    cs = json.load(open('cs2_phoenix/phoenix_summary.json'))['skins'][65]
    cw = {j['name']: np.array(j['world']) for j in cs}  # Y-up, metres, faces +Z
    out = []
    for body in ('femalebody', 'malebody'):
        sk, gw = gta_world(f'{body}_dump.json')
        pref = collections.Counter(b['name'].split('_')[0] for b in sk)
        with open(f'gta_skeleton_{body}.txt', 'w') as f:
            f.write(f'# ambient_{body}.#ft skeleton: {len(sk)} bones; prefixes {dict(pref.most_common())}\n# i name joaat(name) tag parent world_xyz(Z-up)\n')
            for i, b in enumerate(sk):
                p = gw[b['name']]
                f.write(f"{i} {b['name']} {b['hash']:#010x} {b['tag']} {b['parent']} {p[0]:.3f} {p[1]:.3f} {p[2]:.3f}\n")
        out.append((body, sk, gw, pref))
    # proportions
    def seg(w, a, b): return float(np.linalg.norm(w[a] - w[b])) if a in w and b in w else float('nan')
    rows = []
    for body, sk, gw, pref in out:
        g2 = {k: np.array([v[0], v[2], v[1]]) for k, v in gw.items()}  # to Y-up-ish for height = index 1
        rows.append((body, dict(
            pelvis_h=g2['SKEL_Pelvis'][1], head_h=g2['SKEL_Head'][1], neck_h=g2['SKEL_Neck0'][1] if 'SKEL_Neck0' in g2 else float('nan'),
            thigh=seg(gw, 'SKEL_L_Thigh', 'SKEL_L_Calf'), shin=seg(gw, 'SKEL_L_Calf', 'SKEL_L_Foot'),
            upperarm=seg(gw, 'SKEL_L_UpperArm', 'SKEL_L_Forearm'), forearm=seg(gw, 'SKEL_L_Forearm', 'SKEL_L_Hand'),
            shoulder_w=seg(gw, 'SKEL_L_UpperArm', 'SKEL_R_UpperArm'), hip_w=seg(gw, 'SKEL_L_Thigh', 'SKEL_R_Thigh'),
            spine=seg(gw, 'SKEL_Pelvis', 'SKEL_Neck0'))))
    rows.append(('cs2_phoenix', dict(
        pelvis_h=cw['pelvis'][1], head_h=cw['head_0'][1], neck_h=cw['neck_0'][1],
        thigh=seg(cw, 'leg_upper_L', 'leg_lower_L'), shin=seg(cw, 'leg_lower_L', 'ankle_L'),
        upperarm=seg(cw, 'arm_upper_L', 'arm_lower_L'), forearm=seg(cw, 'arm_lower_L', 'hand_L'),
        shoulder_w=seg(cw, 'arm_upper_L', 'arm_upper_R'), hip_w=seg(cw, 'leg_upper_L', 'leg_upper_R'),
        spine=seg(cw, 'pelvis', 'neck_0'))))
    with open('bone_map_cs2_to_gta.txt', 'w') as f:
        f.write('# proportions (metres, bind pose)\n')
        keys = list(rows[0][1].keys())
        f.write('%-12s ' % 'model' + ' '.join('%10s' % k for k in keys) + '\n')
        for name, d in rows:
            f.write('%-12s ' % name + ' '.join('%10.3f' % float(d[k]) for k in keys) + '\n')
        f.write('\n# CS2 bone -> GTA VI bone   (GTA world pos ambient_malebody, Z-up | CS2 world pos, Y-up)\n')
        gw = out[1][2]
        for c, gname in MAP:
            gp = gw.get(gname); cp = cw.get(c)
            f.write(f"{c:22s} -> {gname:34s} {'' if gp is None else np.round(gp,3).tolist()} | {'' if cp is None else np.round(cp,3).tolist()}\n")
        f.write('\n# CS2 bones not mapped: ' + ', '.join(sorted(set(cw) - {c for c, _ in MAP})) + '\n')
    print(open('bone_map_cs2_to_gta.txt').read())

main()
