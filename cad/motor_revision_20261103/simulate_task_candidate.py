"""Task-level, reproducible envelope and quasi-static candidate simulation.

Does not modify native CAD or overwrite the project's historical simulation.
It cannot establish manufacturing readiness or replace motor/spring measurements.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import math
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parents[1]
OUT=ROOT/'task_simulation'
G=9.81
RATED_TORQUE=.2941995
STALL_TORQUE=1.176798
WHEEL_R=.030
WIDTH=28.
RATIO=.8
ETA=.90


def geometry(length,diameter):
    d=np.asarray(diameter)
    offset=np.sqrt((d/2)**2-14**2)-30
    halfbase=np.sqrt(length**2-(2*offset)**2)
    angle=np.degrees(2*np.arccos(2*offset/length))
    return offset,halfbase,angle


def insertion(length,opening):
    return 2*math.hypot(length*math.cos(math.radians(opening/2))/2+30,14)


def forces(length,diameter,mass=1.6,mu=.15,k=.029,free=0.,linear_mass=.12,
           tether_mu=.5,rr=.08,distance=10.,accel=0.,eta=ETA,rated=RATED_TORQUE):
    _,a,beta=geometry(length,diameter)
    normal=2*k*(beta-free)/(a/1000)
    friction=mu*(normal+mass*G)
    motor=2*rated*RATIO*eta/WHEEL_R
    available=np.minimum(friction,motor)
    drag=distance*linear_mass*G*tether_mu+rr*mass*G
    demand=drag+mass*accel
    torque=demand*WHEEL_R/(2*RATIO*eta)
    return dict(normal_N=normal,friction_N=friction,motor_limit_N=motor,
                available_N=available,demand_N=demand,safety=available/demand,
                margin_N=available-demand,torque_each_Nm=torque)


def json_value(x):
    if isinstance(x,np.ndarray): return x.tolist()
    if isinstance(x,np.generic): return x.item()
    raise TypeError(type(x).__name__)


def write_json(name,payload):
    (OUT/name).write_text(json.dumps(payload,ensure_ascii=False,indent=2,default=json_value),encoding='utf-8')


def write_csv(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def y_gap(a,b): return max(a[0]-b[1],b[0]-a[1],0.)


def circle_rectangle_gap(center,radius,box_center,half_size,rotation):
    q=(np.asarray(center)-box_center)@rotation
    q=np.abs(q)-half_size
    if np.any(q>0): return float(np.linalg.norm(np.maximum(q,0))-radius)
    return float(max(q)-radius)


def box_vertices(center,half_size,rotation):
    return np.array([center+rotation@np.array([i*half_size[0],j*half_size[1]])
                     for i,j in itertools.product((-1,1),repeat=2)])


def box_projection_gap(a,b):
    """SAT separation is a conservative lower bound on disjoint planar distance."""
    va=box_vertices(a['center'],a['half'],a['rotation'])
    vb=box_vertices(b['center'],b['half'],b['rotation'])
    separations=[]
    for axis in (a['rotation'][:,0],a['rotation'][:,1],b['rotation'][:,0],b['rotation'][:,1]):
        pa,pb=va@axis,vb@axis
        separations.append(max(float(min(pa)-max(pb)),float(min(pb)-max(pa))))
    return max(separations)


def pose_geometry(length,beta,gear_y=22,relocated_camera=True,pipe=140,motor_center_distance=45.,rail_joint_cutback=14.,wheel_gear_radius=21.,motor_gear_radius=None):
    """Exact cylinder/box envelopes for the named subset, not all 118 components.

    Centers are expressed in global X,Z. All circles are finite cylinders along Y.
    Imported wheel/hub solids stand for purchased envelopes: their interfaces need
    explicit native bores, and are excluded from collision claims here.
    """
    t=math.radians(beta/2)
    offset=length*math.cos(t)/2
    halfbase=length*math.sin(t)
    objects=[]
    for name,x,z in [('rear_wheel',-halfbase,-offset),('center_wheel',0,offset),('front_wheel',halfbase,-offset)]:
        objects.append(dict(name=name,kind='cylinder',center=np.array([x,z]),radius=30.,ys=(-14.,14.),contact=True))
    for side in (-1,1):
        tag='rear' if side<0 else 'front'
        active=np.array([side*halfbase,-offset])
        u=np.array([-side*math.sin(t),math.cos(t)])
        n=np.array([side*math.cos(t),math.sin(t)])
        basis=np.column_stack((u,n))
        shaft=active+motor_center_distance*n
        housing=active+(motor_center_distance+6.8)*n
        sign=-side
        def ys(a,b): return tuple(sorted((sign*a,sign*b)))
        objects.extend([
            dict(name=tag+'_wheel_gear',kind='cylinder',center=active,radius=wheel_gear_radius,ys=ys(gear_y-3.5,gear_y+3.5)),
            dict(name=tag+'_motor_gear',kind='cylinder',center=shaft,radius=(motor_center_distance-19. if motor_gear_radius is None else motor_gear_radius),ys=ys(gear_y-3.5,gear_y+3.5)),
            dict(name=tag+'_gearbox',kind='cylinder',center=housing,radius=18.5,ys=ys(-16.,8.)),
            dict(name=tag+'_motor',kind='cylinder',center=housing,radius=16.35,ys=ys(-37.7,-16.)),
            dict(name=tag+'_encoder',kind='cylinder',center=housing,radius=16.9,ys=ys(-51.5,-37.7)),
            dict(name=tag+'_boss',kind='cylinder',center=shaft,radius=11.95/2,ys=ys(8.,14.)),
            dict(name=tag+'_shaft',kind='cylinder',center=shaft,radius=3.,ys=ys(14.,29.2)),
        ])
        for rail_y in (-35,35):
            rail_start,rail_end=14.,length-rail_joint_cutback
            objects.append(dict(name=tag+f'_rail_{rail_y}',kind='box',center=active+u*(rail_start+rail_end)/2,
                half=np.array([(rail_end-rail_start)/2,8.]),rotation=basis,ys=(rail_y-3.5,rail_y+3.5)))
        # Small enclosure changes avoid center-wheel and rail overlap. Not a
        # claim that the envelope has become a designed, hollow enclosure.
        objects.append(dict(name=tag+'_bay',kind='box',center=active+u*(length/2+4.5)+n,
            half=np.array([45.,15.]),rotation=basis,ys=(-31.,31.),envelope=True))
        # Electronics and mounts are only represented by their bay envelope, not
        # certified inside a hollow, manufacturable enclosure.
        if side>0:
            if relocated_camera:
                c=active-55*u+55*n
                rot=basis
            else:
                c=np.array([175.,0.]);rot=np.eye(2)
            objects.append(dict(name='camera',kind='box',center=c,half=np.array([25.,16.]),rotation=rot,ys=(-24.,24.)))
            if relocated_camera:
                objects.append(dict(name='lens',kind='box',center=c-28.5*u,
                    half=np.array([3.5,9.]),rotation=rot,ys=(-9.,9.)))
    margins=[]
    for ob in objects:
        y=max(abs(v) for v in ob['ys'])
        if ob['kind']=='cylinder': z=abs(ob['center'][1])+ob['radius']
        else: z=max(abs(v[1]) for v in box_vertices(ob['center'],ob['half'],ob['rotation']))
        margins.append((ob['name'],pipe/2-math.hypot(y,z)))
    pairs=[]
    # Report pairs with finite-Y overlap. Gear tooth envelope overlap is expected
    # for a mesh and cannot establish actual tooth interference.
    for a,b in itertools.combinations(objects,2):
        if set((a['name'],b['name']))=={'camera','lens'}: continue # intentional interface
        if ('wheel_gear' in a['name'] and 'motor_gear' in b['name']) or ('wheel_gear' in b['name'] and 'motor_gear' in a['name']):
            if a['name'].split('_')[0]==b['name'].split('_')[0]: continue
        # Same motor subassembly intentionally joins at interfaces.
        component_classes=('gearbox','motor','encoder','boss','shaft','gear')
        if a['name'].split('_')[0]==b['name'].split('_')[0]:
            suffixes=[a['name'].split('_',1)[-1],b['name'].split('_',1)[-1]]
            if all(x in ('gearbox','motor','encoder','boss','shaft','motor_gear') for x in suffixes): continue
        yg=y_gap(a['ys'],b['ys'])
        if a['kind']=='box' and b['kind']=='box':
            pg=box_projection_gap(a,b)
        elif a['kind']=='cylinder' and b['kind']=='cylinder':
            pg=float(np.linalg.norm(a['center']-b['center'])-a['radius']-b['radius'])
        else:
            circ,box=(a,b) if a['kind']=='cylinder' else (b,a)
            pg=circle_rectangle_gap(circ['center'],circ['radius'],box['center'],box['half'],box['rotation'])
        gap=math.hypot(max(pg,0),yg) if yg>0 else pg
        # Static bay/rail interface gets 0.5mm assembly allowance, not the 2mm
        # reserve applied to moving or unrelated parts.
        threshold=.5 if ('_rail_' in a['name'] and '_bay' in b['name']) or ('_rail_' in b['name'] and '_bay' in a['name']) else 2.
        if gap<threshold-1e-7: pairs.append(dict(a=a['name'],b=b['name'],gap_mm=gap,
            planar_gap_mm=pg,y_gap_mm=yg,screening_threshold_mm=threshold))
    return objects,margins,pairs


def axial_interfaces(gear_y,hub_len,bearing_y):
    interval=(gear_y-3.5,gear_y+3.5)
    overlap=lambda a,b:max(0.,min(a[1],b[1])-max(a[0],b[0]))
    flat=(17.2,29.2)
    return dict(gear_interval_mm=interval,hub_length_mm=hub_len,bearing_center_mm=bearing_y,
        gear_hub_axial_gap_mm=interval[0]-hub_len/2,
        gear_bearing_axial_gap_mm=bearing_y-3.5-interval[1],
        flat_engagement_mm=overlap(interval,flat),gear_face_width_mm=7,
        full_flat_engagement=overlap(interval,flat)>=7-1e-8,
        shaft_remaining_past_bearing_mm=37-(bearing_y+3.5),
        passed=interval[0]-hub_len/2>=.5 and bearing_y-3.5-interval[1]>=.5 and overlap(interval,flat)>=7-1e-8)


def minmax(x): return [float(np.min(x)),float(np.max(x))]


def trajectory(mass,k,free,eta,rated,mu,external_contact_length=0.,dt=.01):
    """Ideal speed-controlled translation with 1s acceleration and stopping ramp.

    Rotating inertia and control bandwidth are unavailable; this is not a real
    controller model and must not be read as a measured travel time.
    """
    x=0.;v=0.;time=0.;rows=[];energy_residual=0.
    limits=forces(165,160,mass=mass,k=k,free=free,mu=mu,eta=eta,rated=rated)
    capacity=float(limits['available_N'])
    for step in range(15000):
        target=min(.15,.15*time,math.sqrt(max(0,2*.15*(10-x))))
        requested_acc=np.clip((target-v)/dt,-.15,.15)
        drag=(x+external_contact_length)*.12*G*.5+.08*mass*G
        # Torque limit is symmetric; friction capacity in reverse is assumed.
        commanded=mass*requested_acc+drag
        actual_force=float(np.clip(commanded,-capacity,capacity))
        accel=(actual_force-drag)/mass
        new_v=max(0,v+accel*dt)
        step_distance=.5*(new_v+v)*dt
        energy_residual+=.5*mass*(new_v**2-v**2)-(actual_force-drag)*step_distance
        x+=step_distance;v=new_v;time+=dt
        torque=abs(actual_force)*WHEEL_R/(2*RATIO*eta)
        rows.append(dict(t_s=time,x_m=x,v_m_s=v,force_N=actual_force,resistance_N=drag,torque_each_Nm=torque,
            estimated_current_each_A=.15+torque/STALL_TORQUE*(2.4-.15)))
        if x>=10-1e-5 and v<.003:break
    torque_rms=math.sqrt(float(np.mean([r['torque_each_Nm']**2 for r in rows])))
    return dict(reached_10m=x>=10-1e-4,time_s=time,end_distance_m=x,
        peak_speed_m_s=max(r['v_m_s'] for r in rows),peak_torque_each_Nm=max(r['torque_each_Nm'] for r in rows),
        rms_torque_each_Nm=torque_rms,peak_estimated_current_A=max(r['estimated_current_each_A'] for r in rows),
        external_cable_contact_length_m=external_contact_length,time_step_s=dt,
        translational_work_energy_residual_J=energy_residual,
        assumptions='ideal speed tracking; translation only, rotating inertia/control dynamics omitted'),rows


def run():
    OUT.mkdir(exist_ok=True)
    d=np.linspace(140,160,201)
    force_rows=[]
    comparisons=[]
    worst_corner=None
    for length in (150,160,165,170):
        _,a,beta=geometry(length,d)
        steady=forces(length,d,mass=1.8)
        start=forces(length,d,mass=1.8,accel=.15)
        nom=forces(length,d,mass=1.6,mu=.3,linear_mass=.08,tether_mu=.35,rr=.05)
        comparisons.append(dict(length_mm=length,angle_range_deg=minmax(beta),
            wheelbase_range_mm=minmax(2*a),wheel_only_insertion_envelope_135deg_mm=insertion(length,135),
            steady_worst_safety_min=float(np.min(steady['safety'])),
            start_worst_safety_min=float(np.min(start['safety'])),
            min_normal_N=float(np.min(steady['normal_N'])),nominal_safety_min=float(np.min(nom['safety']))))
        if length==165:
            for i,diam in enumerate(d):
                force_rows.append(dict(pipe_id_mm=float(diam),angle_deg=float(beta[i]),
                    wheelbase_mm=float(2*a[i]),normal_N=float(steady['normal_N'][i]),
                    worst_steady_force_N=float(steady['available_N'][i]),
                    worst_steady_resistance_N=float(steady['demand_N']),
                    worst_steady_safety=float(steady['safety'][i]),
                    worst_start_safety=float(start['safety'][i])))
    write_csv('pipe_sweep.csv',force_rows)
    # Deterministic uncertainty corners, not a probability model.
    corners=[]
    for diam,mass,mu,k_factor,free,eta,rated_factor in itertools.product(
        (140,160),(1.4,1.8),(.15,.5),(.9,1.1),(0,5),(.85,.9),(.8,1.0)):
        f=forces(165,diam,mass=mass,mu=mu,k=.029*k_factor,free=free,eta=eta,
            rated=RATED_TORQUE*rated_factor,accel=.15)
        corners.append(dict(pipe_mm=diam,mass_kg=mass,mu=mu,k_factor=k_factor,
            free_deg=free,eta=eta,rated_factor=rated_factor,
            safety=float(f['safety']),margin_N=float(f['margin_N']),torque_each_Nm=float(f['torque_each_Nm'])))
    worst_corner=min(corners,key=lambda x:x['safety'])
    write_csv('uncertainty_corners.csv',corners)
    # Reproducible uncertainty sample; percentages describe sampled assumptions.
    rng=np.random.default_rng(20261103)
    count=200_000
    mc=forces(165,rng.uniform(140,160,count),mass=rng.uniform(1.4,1.8,count),
        mu=rng.uniform(.15,.5,count),k=.029*rng.uniform(.9,1.1,count),free=rng.uniform(0,5,count),
        linear_mass=rng.uniform(.05,.12,count),tether_mu=rng.uniform(.2,.5,count),
        rr=rng.uniform(.03,.08,count),eta=rng.uniform(.85,.9,count),
        rated=RATED_TORQUE*rng.uniform(.8,1,count),accel=.15)
    mc_summary=dict(samples=count,seed=20261103,
        fraction_positive_margin=float(np.mean(mc['margin_N']>0)),
        fraction_safety_ge_1p2=float(np.mean(mc['safety']>=1.2)),
        fraction_safety_ge_1p5=float(np.mean(mc['safety']>=1.5)),
        safety_percentiles={str(p):float(np.percentile(mc['safety'],p)) for p in (0,1,5,50,95,100)},
        interpretation='sampled model coverage; not real-world success probability')
    # Full articulation of the modeled subset: operating ID160 through insertion.
    beta_min=float(geometry(165,160)[2])
    pose_rows=[]; conflicts={}; min_body=(None,float('inf')); min_insertion=float('inf')
    for beta in np.linspace(beta_min,135,551):
        implied_d=2*math.hypot(165*math.cos(math.radians(beta/2))/2+30,14)
        operating=implied_d>=140
        pipe=implied_d if operating else 140.
        obs,margins,pairs=pose_geometry(165,float(beta),pipe=pipe)
        body=[(n,v) for n,v in margins if not n.endswith('_wheel')]
        critical=min(body,key=lambda x:x[1])
        if critical[1]<min_body[1]: min_body=(critical[0],critical[1])
        if beta>=135-1e-7: min_insertion=min(v for _,v in margins)
        for pair in pairs:
            key=(pair['a'],pair['b'])
            if key not in conflicts or pair['gap_mm']<conflicts[key]['gap_mm']:
                conflicts[key]=dict(pair,beta_deg=float(beta))
        pose_rows.append(dict(beta_deg=float(beta),test_pipe_id_mm=float(pipe),
            wheel_contact_equivalent_pipe_mm=float(implied_d),minimum_nonwheel_pipe_gap_mm=critical[1],
            minimum_all_pipe_gap_mm=min(v for _,v in margins),pair_count_below_2mm=len(pairs)))
    write_csv('articulation_sweep.csv',pose_rows)
    _,_,old_camera=pose_geometry(165,float(geometry(165,150)[2]),gear_y=18,relocated_camera=False,pipe=150)
    camera_conflicts=[p for p in old_camera if 'camera' in (p['a'],p['b'])]
    interfaces={'as_proposed':axial_interfaces(18,36,23),
                'refined_same_part_count':axial_interfaces(22,32,29.5),
                'center_shaft':'baseline D10 vs bearing ID8 incompatible; candidate must change center shaft to D8 and specify hub bores'}
    trajectories={}
    for label,params in (
        ('reference_motor_worst_tether',dict(mass=1.8,k=.029,free=0,eta=.9,rated=RATED_TORQUE,mu=.15)),
        ('conservative_corner',dict(mass=1.4,k=.029*.9,free=5,eta=.85,rated=RATED_TORQUE*.8,mu=.15)),
        ('external_5m_also_dragged',dict(mass=1.4,k=.029*.9,free=5,eta=.85,rated=RATED_TORQUE*.8,mu=.15,external_contact_length=5))):
        result,history=trajectory(**params)
        trajectories[label]=result
        write_csv('trajectory_'+label+'.csv',history)
    refined_dt,_=trajectory(mass=1.4,k=.029*.9,free=5,eta=.85,rated=RATED_TORQUE*.8,mu=.15,dt=.005)
    assert trajectories['conservative_corner']['reached_10m'] and refined_dt['reached_10m']
    assert abs(trajectories['conservative_corner']['time_s']-refined_dt['time_s'])<.03
    assert abs(trajectories['conservative_corner']['translational_work_energy_residual_J'])<1e-7
    assert trajectories['conservative_corner']['peak_speed_m_s']<=.15000001
    length_spatial=[]
    for length in (150,160,165,170):
        count_conflicts=0;pair_set=set()
        for pipe in (140,150,160):
            beta=float(geometry(length,pipe)[2])
            _,_,pairs=pose_geometry(length,beta,pipe=pipe)
            count_conflicts+=len(pairs)
            pair_set.update((p['a'],p['b']) for p in pairs)
        length_spatial.append(dict(length_mm=length,test_states=3,
            flagged_pair_states=count_conflicts,pairs='; '.join(a+' / '+b for a,b in sorted(pair_set))))
    write_csv('geometry_length_variants.csv',length_spatial)
    # Relative material estimate only; source CAD lacks a verified mass BOM.
    gear_delta=2*math.pi/4*((52**2-6**2)-(27**2-6**2))*7*7.85e-6
    rail_delta=4*(137-122)*7*16*2.7e-6
    hub_saved_steel=3*math.pi*(9**2-4**2)*(36-32)*7.85e-6
    hub_saved_aluminium=3*math.pi*(9**2-4**2)*(36-32)*2.7e-6
    center_saved=math.pi/4*(10**2-8**2)*92*7.85e-6
    mass_est=dict(assumptions='steel gear annular envelopes rho7850; four solid aluminium 7x16 rails rho2700',
        gear_envelope_delta_kg=gear_delta,rail_delta_kg=rail_delta,
        combined_delta_kg=gear_delta+rail_delta,
        nominal_if_old_was_1p6kg=1.6+gear_delta+rail_delta,
        upper_if_old_was_1p8kg=1.8+gear_delta+rail_delta,
        old_mass_must_not_exceed_for_1p8kg_cap=1.8-gear_delta-rail_delta,
        saving_if_hubs_are_steel_kg=hub_saved_steel,saving_if_hubs_are_aluminium_kg=hub_saved_aluminium,
        saving_if_center_axle_is_steel_kg=center_saved,
        partial_refined_nominal_mass_range_kg=[1.6+gear_delta+rail_delta-hub_saved_steel-center_saved,
                                             1.6+gear_delta+rail_delta-hub_saved_aluminium-center_saved],
        status='conditional estimate; gear teeth, lightening pockets, mounts, cable changes and real BOM unverified')
    # Requirement for rated torque and minimum friction at the severe model corner.
    severe=forces(165,160,mass=1.4,k=.029*.9,free=5,eta=.85,rated=RATED_TORQUE*.8,accel=.15)
    n_total=float(severe['normal_N'])+1.4*G
    traction_req=dict(min_mu_for_motion=float(severe['demand_N'])/n_total,
        min_mu_for_1p5_factor=1.5*float(severe['demand_N'])/n_total,
        min_k_for_1p5_factor_at_mu_0p15=float((1.5*float(severe['demand_N'])/.15-1.4*G)
              *(geometry(165,160)[1]/1000)/(2*(geometry(165,160)[2]-5)))/.9)
    all_cable=forces(165,160,mass=1.4,k=.029*.9,free=5,eta=.85,
                     rated=RATED_TORQUE*.8,accel=.15,distance=15)
    cable_sensitivity=dict(contacted_lengths_m=[10,15],
        at_15m_contacted=dict(safety=float(all_cable['safety']),margin_N=float(all_cable['margin_N']),
            required_force_N=float(all_cable['demand_N']),available_N=float(all_cable['available_N']),
            required_mu=float(all_cable['demand_N'])/n_total),
        interpretation='15m total cable does not imply all 15m are sliding; this tests an additional5m outside the pipe also sliding')
    # The historical statics put all vehicle weight on the driven pair. Actual
    # gravity moments depend on the mass and position of each item. f below is
    # effective weight contribution, not a measured support reaction fraction.
    weight_sensitivity=[]
    for fraction in (.4,.5,.6,.75,1.):
        drive_normal=float(severe['normal_N'])+fraction*1.4*G
        capacity=min(.15*drive_normal,float(severe['motor_limit_N']))
        weight_sensitivity.append(dict(effective_weight_factor=fraction,
            steady_safety=capacity/(float(severe['demand_N'])-1.4*.15),
            restart_safety=capacity/float(severe['demand_N']),
            interpretation='sensitivity only; real component mass moments not supplied'))
    # Static current proxy uses old motor assumptions; no thermal acceptance.
    worst_start=forces(165,160,mass=1.8,accel=.15,eta=.85)
    torque=float(worst_start['torque_each_Nm'])
    current=.15+torque/STALL_TORQUE*(2.4-.15)
    motor=dict(target_speed_m_s=.15,target_motor_rpm=.15/(math.pi*.06)*60*.8,
        required_torque_each_worst_start_Nm=torque,
        torque_for_1p5_factor_Nm=torque*1.5,estimated_current_each_A=current,
        reference_rated_torque_Nm=RATED_TORQUE,reference_rated_current_A=.65,
        measurement_status='not measured; torque/current/speed inputs are old design assumptions',
        thermal_and_control_status='unknown: motor temperature, PWM ripple, encoder resolution and low-speed control unvalidated')
    matrix=[
        dict(item='140-160mm straight horizontal pipe geometry',status='conditional_pass',evidence='201 pipe sizes, wheels retain contact in ideal kinematics'),
        dict(item='135deg insertion of modeled subset into ID140',status='conditional_pass' if min_insertion>=3 else 'fail',evidence=f'min radial clearance {min_insertion:.4f}mm'),
        dict(item='motor-wheel separation',status='conditional_pass',evidence='3.3mm best eccentric direction; actual tolerances and mount angle still need CAD'),
        dict(item='original proposed axial interfaces',status='fail',evidence='gear/hub/bearing overlap and incomplete D-flat engagement'),
        dict(item='refined axial interfaces',status='conditional_pass' if interfaces['refined_same_part_count']['passed'] else 'fail',evidence='gear plane22, hubL32, gear-side bearing29.5; retention hardware not designed'),
        dict(item='0.15m/s and 10m pulling under old motor assumptions',status='conditional_pass' if min(c['margin_N'] for c in corners)>0 else 'fail',evidence=f'worst tested corner SF {worst_corner["safety"]:.4f}'),
        dict(item='recommended 1.5 traction factor, not original hard requirement',status='fail' if worst_corner['safety']<1.5 else 'conditional_pass',evidence='separate engineering reserve criterion'),
        dict(item='10m travel if additional external5m cable is dragged',status='fail' if float(all_cable['margin_N'])<0 else 'conditional_pass',evidence=f'conservative case SF {float(all_cable["safety"]):.4f}'),
        dict(item='robot mass <=1.8kg',status='unverified',evidence='nominal envelope estimate near limit; no verified mass BOM'),
        dict(item='no additional idler/belt',status='conceptually_preserved',evidence='existing parts resized/repositioned; mount fasteners and supports remain to be designed'),
        dict(item='full native CAD interference and assembly paths',status='not_verified',evidence='only named primitive envelopes checked; source remains unchanged'),
        dict(item='manufacturing strength, springs and thermal/control',status='not_verified',evidence='no materials/actual motor curve/spring fatigue/temperature test'),
        dict(item='gravity moments after motor/camera relocation',status='not_verified',evidence='old statics retained; additional effective-weight sensitivity can lose margin'),
    ]
    native_path=OUT/'native_kernel_probe.json'
    native=json.loads(native_path.read_text(encoding='utf-8-sig')) if native_path.exists() else None
    summary=dict(overall='not_ready_for_complete_task_acceptance',
        candidate={'arm_mm':165,'wheel_mm':[60,28],'gears':[50,40],'module':1,'gear_face_mm':7,'opening_deg':135},
        scope='quasi-static forces, finite-width primitive envelopes; not FEA, native CAD update or physical test',
        source_refs=['design/basic_mechanical_scheme.md','simulation/v_pipe_robot_sim.py',
                     'cad/motor_revision_20261103/audit/motor_input.json','cad/motor_revision_20261103/arm_study/README.md'],
        assumptions={'dry_horizontal_pipe_only':True,'pipe_mu_range':[.15,.5],
            'motor_torque_is_reference_not_measured':True,'wheel_width_mm_is_placeholder':28,
            'recommended_body_clearance_mm':2,'recommended_insertion_clearance_mm':3,
            'recommended_safety_factor_1p5_is_additional_reserve_not_user_standard':True},
        arm_comparison=comparisons,interfaces=interfaces,motor=motor,mass=mass_est,
        trajectories=trajectories,geometry_length_variants=length_spatial,
        cable_contact_sensitivity=cable_sensitivity,
        effective_weight_sensitivity=weight_sensitivity,
        verification={'half_time_step_reached_10m':refined_dt['reached_10m'],
            'half_time_step_time_s':refined_dt['time_s'],
            'work_energy_residual_J':trajectories['conservative_corner']['translational_work_energy_residual_J'],
            'native_kernel_pairs_matching_prediction':sum(bool(r['matches_analytic_prediction']) for r in native['results']) if native else None},
        kernel_probe=native,
        refined_geometry_changes={'gear_plane_from_center_mm':22,'hub_length_mm':32,
            'gear_side_bearing_y_abs_mm':29.5,'center_axle_diameter_mm':8,
            'bay_outer_envelope_mm':[90,62,30],
            'camera_center_arm_coordinates_mm':[-55,55],
            'camera_axes':'length aligned with arm; lens faces away from center joint'},
        deterministic_corner_count=len(corners),worst_corner=worst_corner,traction_requirements=traction_req,
        monte_carlo=mc_summary,spatial=dict(articulation_samples=len(pose_rows),
            object_count=len(obs),min_nonwheel_pipe_gap_mm=min_body,
            insertion_min_radial_gap_mm=min_insertion,
            pairs_below_2mm=list(conflicts.values()),original_camera_conflicts=camera_conflicts,
            omitted=['true gear teeth','hollow enclosure details and PCB mounts','spring legs and stops',
                     'unrevised harness/tether route','hub bores, retention and fastener access']),
        acceptance=matrix)
    write_json('results.json',summary)
    write_json('assumptions_and_requirements.json',dict(source_refs=summary['source_refs'],assumptions=summary['assumptions'],acceptance=matrix))
    # Verify selected originals were preserved throughout this simulation.
    selected=json.loads((REPO/'cad/solidworks/CURRENT_MODEL.json').read_text(encoding='utf-8-sig'))
    integrity=[dict(path=e['path'],unchanged=hashlib.sha256((REPO/e['path']).read_bytes()).hexdigest()==e['sha256']) for e in selected['files']]
    assert all(e['unchanged'] for e in integrity)
    write_json('source_integrity.json',integrity)
    # Scientific plots, not renderings of modified native CAD.
    fig,axes=plt.subplots(2,2,figsize=(12,8))
    ax=axes[0,0]
    for length,color in ((150,'#777777'),(165,'#2678b6'),(170,'#a67a24')):
        f=forces(length,d,mass=1.8,accel=.15)
        ax.plot(d,f['safety'],label=f'L{length}',color=color)
    f15=forces(165,d,mass=1.4,k=.029*.9,free=5,eta=.85,rated=RATED_TORQUE*.8,accel=.15,distance=15)
    ax.plot(d,f15['safety'],label='L165, conservative, 15m sliding',color='crimson')
    ax.axhline(1,color='crimson',ls='--',label='motion threshold 1.0')
    ax.axhline(1.5,color='#228044',ls=':',label='additional reserve 1.5')
    ax.set(xlabel='Pipe ID (mm)',ylabel='Available traction / demand',title='Dry mu=0.15, worst tether, 1s start');ax.legend(fontsize=8)
    ax=axes[0,1];ax.hist(mc['safety'],bins=80,color='#2678b6')
    ax.axvline(1,color='crimson',ls='--');ax.axvline(1.5,color='#228044',ls=':')
    ax.set(xlabel='Traction factor',ylabel='Samples',title='200,000 assumed combinations, 10m sliding')
    ax=axes[1,0]
    ax.plot([p['beta_deg'] for p in pose_rows],[p['minimum_nonwheel_pipe_gap_mm'] for p in pose_rows],label='Nonwheel to pipe')
    ax.axhline(2,color='crimson',ls='--',label='2mm screening margin')
    ax.set(xlabel='V opening (deg)',ylabel='Clearance (mm)',title='Named envelope subset, refined layout');ax.legend(fontsize=8)
    ax=axes[1,1];ax.axis('off')
    text='L165 / D60 W28 / m1 50T:40T\n\n'
    text+=f'Worst tested corner factor: {worst_corner["safety"]:.3f}\n'
    text+=f'Initial interface proposal: FAIL\nRefined gear plane: 22 mm\n'
    text+=f'Min insertion radial gap: {min_insertion:.2f} mm\n'
    text+=f'15m sliding corner factor: {float(all_cable["safety"]):.3f} FAIL\n'
    text+='Partial nominal mass: 1.75-1.79 kg, unverified\n\n'
    text+='Full CAD, strength and thermal acceptance: NOT VERIFIED'
    ax.text(.02,.92,text,va='top',fontsize=11)
    for ax in axes.flat[:3]:ax.grid(alpha=.2)
    fig.tight_layout();fig.savefig(OUT/'task_simulation_summary.png',dpi=170);plt.close(fig)
    fig,axes=plt.subplots(3,1,figsize=(13,9))
    for ax,pipe in zip(axes,(140,150,160)):
        beta=float(geometry(165,pipe)[2]);obs,_,_=pose_geometry(165,beta,pipe=pipe)
        ax.axhline(pipe/2,color='#999999');ax.axhline(-pipe/2,color='#999999')
        for ob in obs:
            col='#2678b6' if ob['name'].endswith('_wheel') else '#d68c29' if 'gear' in ob['name'] else '#658e68'
            if ob['kind']=='cylinder':ax.add_patch(Circle(ob['center'],ob['radius'],fill=False,edgecolor=col,lw=1.1))
            else:ax.add_patch(Polygon(box_vertices(ob['center'],ob['half'],ob['rotation'])[[0,1,3,2]],fill=False,edgecolor=col,lw=1.1))
        ax.set(xlim=(-230,280),ylim=(-85,85),aspect='equal',xlabel='X (mm)',ylabel='Z (mm)',title=f'ID{pipe}, L165, angle {beta:.1f} deg; projected finite-Y envelopes')
    fig.tight_layout();fig.savefig(OUT/'candidate_envelopes.png',dpi=170);plt.close(fig)
    print(json.dumps(dict(overall=summary['overall'],worst_corner=worst_corner,
        min_body_gap=min_body,insertion_gap=min_insertion,conflicts=list(conflicts.values()),
        axial=interfaces,camera=camera_conflicts,mass=mass_est,motor=motor,monte_carlo=mc_summary),
        ensure_ascii=False,indent=2,default=json_value))


if __name__=='__main__':run()
