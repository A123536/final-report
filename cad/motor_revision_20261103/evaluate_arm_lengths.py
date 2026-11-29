"""Expanded dimensional design-space check; no edits to native CAD files.

Motor sizes are fixed by the user's drawing. Traction values below reuse old
design assumptions as conditional calculations, not measurements of this motor.
"""
from __future__ import annotations
import csv
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
OUT=HERE/'arm_study'


def geometry(length,pipe=150,wheel=60,width=28):
    offset=math.sqrt((pipe/2)**2-(width/2)**2)-wheel/2
    height=2*offset
    halfbase=math.sqrt(length**2-height**2)
    beta=math.degrees(2*math.acos(height/length))
    return offset,halfbase,beta


def insertion(length,opening=125,wheel=60,width=28):
    return 2*math.hypot(length*math.cos(math.radians(opening/2))/2+wheel/2,width/2)


def required_opening(length,clearance=3,pipe=140,wheel=60,width=28):
    max_center=math.sqrt((pipe/2-clearance)**2-(width/2)**2)-wheel/2
    return math.degrees(2*math.acos(2*max_center/length))


def main():
    OUT.mkdir(exist_ok=True)
    rows=[]
    for length in (140,150,160,165,170,175,180,190):
        geoms={d:geometry(length,d) for d in (140,150,160)}
        vals={d:2*.029*b/(a/1000) for d,(_,a,b) in geoms.items()}
        # Required 1.5x old worst-case drag at mu=.15 and mass=1.6kg.
        target_normal=1.5*7.29864/.15-1.6*9.81
        required_k=max(target_normal*(a/1000)/(2*b) for _,a,b in geoms.values())
        rows.append(dict(arm_axis_distance_mm=length,
            angle_id140_deg=geoms[140][2],angle_id150_deg=geoms[150][2],angle_id160_deg=geoms[160][2],
            wheelbase_id150_mm=2*geoms[150][1],
            insertion_envelope_at_125deg_mm=insertion(length),
            insertion_radial_clearance_at_125deg_mm=(140-insertion(length))/2,
            opening_for_3mm_radial_clearance_deg=required_opening(length),
            unchanged_25_40_best_motor_wheel_gap_mm=32.5+6.8-30-18.5,
            conditional_min_center_normal_N=min(vals.values()),
            conditional_required_combined_k_Nm_deg=required_k))
    with (OUT/'arm_length_comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    candidates=[]
    for pinion in (25,40,45,50,55,60):
        ratio=40/pinion
        candidates.append(dict(motor_pinion_teeth=pinion,wheel_gear_teeth=40,module=1,
            pinion_tip_diameter_mm=pinion+2,center_distance_mm=(pinion+40)/2,
            optimistic_motor_wheel_gap_mm=(pinion+40)/2+6.8-30-18.5,
            external_ratio=ratio,
            target_motor_rpm_at_0p15ms=.15/(math.pi*.06)*60*ratio,
            conditional_required_motor_torque_Nm_at_1p5_old_worst_drag=1.5*7.29864*.03/(2*ratio*.9),
            conditional_force_if_motor_is_0p2942Nm=2*.2941995*ratio*.9/.03))
    # A constructive pairwise envelope example. Shaft center lies 45 mm normal
    # to the arm at the wheel axis; eccentric housing lies a further 6.8 mm away.
    # Gear plane center=18 mm, flange=8 mm: stack y=[-51.5,+8].
    sample=[]
    for pipe in (140,150,160):
        offset,halfbase,beta=geometry(165,pipe)
        uz=2*offset/165
        nz=math.sqrt(1-uz**2)
        shaft_z=-offset+45*nz
        housing_z=-offset+51.8*nz
        sample.append(dict(pipe_id_mm=pipe,
            wheel_gear_pipe_clearance_mm=pipe/2-math.hypot(offset+21,21.5),
            motor_gear_pipe_clearance_mm=pipe/2-math.hypot(abs(shaft_z)+26,21.5),
            gearbox_pipe_clearance_mm=pipe/2-math.hypot(abs(housing_z)+18.5,16),
            can_pipe_clearance_mm=pipe/2-math.hypot(abs(housing_z)+16.35,37.7),
            encoder_pipe_clearance_mm=pipe/2-math.hypot(abs(housing_z)+16.9,51.5)))
    assert all(r['unchanged_25_40_best_motor_wheel_gap_mm']==rows[0]['unchanged_25_40_best_motor_wheel_gap_mm'] for r in rows)
    for r in rows:
        assert abs((140-insertion(r['arm_axis_distance_mm'],required_opening(r['arm_axis_distance_mm'])))/2-3)<1e-8
    summary={
        'status':'analytic_candidate_not_complete_assembly',
        'arm_lengths':rows,'gear_alternatives':candidates,
        'candidate':{'arm_axis_distance_mm':165,'wheel_mm':[60,28],
            'motor_pinion_teeth':50,'wheel_gear_teeth':40,'module':1,'face_width_mm':7,
            'center_distance_mm':45,'external_ratio':.8,
            'shaft_offset_from_arm_mm':45,'housing_eccentricity_mm':6.8,
            'opening_stop_initial_candidate_deg':135,
            'pairwise_sampled_pipe_clearances':sample,
            'change_part_count':'no idler/belt/new shaft in this concept; actual mount fasteners/interfaces still need design',
            'not_verified':['full assembly interference and insertion path','bay/camera/tether relocation',
                'shaft strength and actual gears','motor torque-speed-temperature envelope at ~38rpm',
                'spring capacity and fatigue after preload changes','actual wheel and connector sizes']},
        'interpretation':'Arm length frees longitudinal packaging but cannot change the mesh center distance. A no-idler candidate must also revise the gear dimensions/ratio and mounting positions.',
        'conditional_load_source':'existing repository simulation assumptions: 7.29864N worst drag, mu=.15, mass1.6kg, k=.029Nm/deg, eta=.9. Not newly measured.'
    }
    (OUT/'expanded_dimensions.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'arms':rows,'gears':candidates,'sample_clearances':sample},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
