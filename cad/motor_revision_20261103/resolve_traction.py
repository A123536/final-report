"""Resolve the failed full-15m-cable case without adding a transmission stage.

User-confirmed: each motor 158g, rated output torque 3kgf.cm. All other hardware
conditions below are explicit design/acceptance specifications, not measurements.
"""
from __future__ import annotations
import csv, hashlib, itertools, json, math
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import simulate_task_candidate as baseline

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'solution_v2'
G=9.81
TORQUE=3*.0980665

def spring_shape(angle,wire=3.,mean=29.,rate_each=.020):
    # Manufacturer's rate per360deg, divided by360 and1000 to Nm/deg.
    turns=206000*wire**4/(10.8*mean*360*1000*rate_each)
    loaded_turns=turns+angle/360
    loaded_mean=mean*turns/loaded_turns
    # Include the extra end-wire turn allowance, not just N*d.
    body_length=(loaded_turns+1)*wire
    index=loaded_mean/wire
    kb=(4*index-1)/(4*index-4)
    return dict(wire_mm=wire,mean_diameter_free_mm=mean,active_turns=turns,
        outer_diameter_loaded_mm=loaded_mean+wire,inner_diameter_loaded_mm=loaded_mean-wire,
        body_length_loaded_mm=body_length,stress_correction=kb)


def model(pipe,mass,k,preload,weight_factor,linear_mass,eta,torque_factor=1.,
          pinion=49,accel=.05,equiv_rotating_mass=2.,normal_allowance=3.,mu=.15,length=165):
    _,a,beta=baseline.geometry(length,pipe)
    moment=k*(beta+preload)
    spring_equiv=2*moment/(a/1000)
    normal_driven=spring_equiv+weight_factor*mass*G-normal_allowance
    normal_center=spring_equiv-(1-weight_factor)*mass*G
    ratio=40/pinion
    friction=mu*normal_driven
    motor=2*TORQUE*torque_factor*ratio*eta/.03
    demand=15*linear_mass*G*.5+.08*mass*G+(mass+equiv_rotating_mass)*accel
    capacity=np.minimum(friction,motor)
    return dict(safety=capacity/demand,margin_N=capacity-demand,capacity_N=capacity,
        friction_N=friction,motor_N=motor,demand_N=demand,normal_center_N=normal_center,
        normal_driven_total_N=normal_driven,torque_each_Nm=demand*.03/(2*ratio*eta),
        spring_each_torque_Nm=moment/2)


def corners(pinion=49,cable=.09,k=.04,preload=15):
    rows=[]
    for pipe,mass,kfac,pdelta,wf,eta,tf,jm in itertools.product(
        (140,160),(1.4,1.8),(.95,1.05),(-2,2),(.4,1.2),(.85,.90),(.8,1.),(0.,2.)):
        r=model(pipe,mass,k*kfac,preload+pdelta,wf,cable,eta,tf,pinion=pinion,equiv_rotating_mass=jm)
        rows.append(dict(pipe_mm=pipe,mass_kg=mass,k_factor=kfac,preload_deg=preload+pdelta,
            effective_weight_factor=wf,eta=eta,torque_factor=tf,equivalent_rotating_mass_kg=jm,
            **{key:float(value) for key,value in r.items()}))
    return rows


def trajectory(config,dt=.01):
    x=v=t=0.;rows=[]
    pipe,mass,k,preload,wf,eta,tf,jm=config
    r=model(pipe,mass,k,preload,wf,.09,eta,tf,equiv_rotating_mass=jm)
    capacity=float(r['capacity_N']);ratio=40/49
    for step in range(20000):
        target=min(.15,.05*t,math.sqrt(max(0.,2*.05*(10-x))))
        acc=float(np.clip((target-v)/dt,-.05,.05))
        resistance=(x+5)*.09*G*.5+.08*mass*G
        requested=resistance+(mass+jm)*acc
        applied=float(np.clip(requested,-capacity,capacity))
        newv=max(0.,v+(applied-resistance)/(mass+jm)*dt)
        x+=(v+newv)*dt/2;v=newv;t+=dt
        rows.append(dict(t_s=t,x_m=x,v_m_s=v,force_N=applied,
            torque_each_Nm=abs(applied)*.03/(2*ratio*eta)))
        if x>=10-1e-4 and v<.001:break
    return dict(reached=x>=10-1e-4,time_s=t,end_distance_m=x,peak_speed=max(r['v_m_s'] for r in rows),
        peak_torque_each_Nm=max(r['torque_each_Nm'] for r in rows),
        rms_torque_each_Nm=math.sqrt(np.mean([r['torque_each_Nm']**2 for r in rows]))),rows


def dump(name,obj):
    (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=lambda x:x.item() if isinstance(x,np.generic) else x.tolist()),encoding='utf-8')

def csv_out(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def main():
    OUT.mkdir(exist_ok=True)
    cases=corners();worst=min(cases,key=lambda r:r['safety'])
    csv_out('verification_corners.csv',cases)
    # Explicit comparison with the failed design, using the same adverse weight
    # contribution and3N normal-load reserve for both versions.
    compare=[]
    for cable in (.08,.09,.10,.12):
        rs=corners(cable=cable)
        compare.append(dict(bundle_mass_g_m=cable*1000,worst_safety=min(x['safety'] for x in rs),
            worst_torque_each_Nm=max(x['torque_each_Nm'] for x in rs)))
    csv_out('cable_mass_sensitivity.csv',compare)
    # Rate/preload selection grid, fixed realistic envelope and full90g/m bundle.
    search=[]
    for kval,pre in itertools.product((.029,.032,.036,.038,.040,.042),(0,5,10,15,20)):
        # Extreme friction: low k/preload, long pipe; extreme torque: high mass,
        # low efficiency and low assumed continuous torque.
        r1=model(160,1.4,kval*.95,pre-2,.4,.09,.85,.8)
        r2=model(160,1.8,kval*.95,pre-2,.4,.09,.85,.8)
        upper=model(140,1.8,kval*1.05,pre+2,1.2,.09,.85,.8)
        search.append(dict(pair_rate_Nm_deg=kval,preload_deg=pre,
            lowest_safety=min(float(r1['safety']),float(r2['safety'])),
            highest_center_load_N=float(upper['normal_center_N']),
            feasible=min(float(r1['safety']),float(r2['safety']))>=1.3 and float(upper['normal_center_N'])<=100))
    csv_out('spring_parameter_search.csv',search)
    assert worst['safety']>=1.3
    # Articulation geometry, preserving the earlier primitive model and adding
    # a load-dependent spring body envelope. Spring legs/supports remain pending.
    pose_rows=[];conflicts={};min_gap=1e9;min_spring_gap=1e9;min_inner=1e9
    beta_min=float(baseline.geometry(165,160)[2])
    for beta in np.linspace(beta_min,130,451):
        equivalent_d=2*math.hypot(165*math.cos(math.radians(beta/2))/2+30,14)
        pipe=max(140.,equivalent_d)
        obs,margins,pairs=baseline.pose_geometry(165,float(beta),pipe=pipe,
            motor_center_distance=44.5,rail_joint_cutback=20)
        nonwheel=min(v for n,v in margins if not n.endswith('_wheel'))
        min_gap=min(min_gap,nonwheel)
        center_z=165*math.cos(math.radians(beta/2))/2
        springs=[]
        for pre in (13,17):
            sh=spring_shape(beta+pre)
            outer_y=14.5+sh['body_length_loaded_mm']
            gap=pipe/2-math.hypot(center_z+sh['outer_diameter_loaded_mm']/2,outer_y)
            min_spring_gap=min(min_spring_gap,gap)
            min_inner=min(min_inner,sh['inner_diameter_loaded_mm'])
            springs.append(gap)
        for p in pairs:
            key=(p['a'],p['b'])
            if key not in conflicts or p['gap_mm']<conflicts[key]['gap_mm']:conflicts[key]=p
        pose_rows.append(dict(angle_deg=beta,pipe_id_mm=pipe,nonwheel_pipe_gap_mm=nonwheel,
            spring_body_pipe_gap_mm=min(springs),other_conflict_count=len(pairs)))
    csv_out('articulation_with_spring_bodies.csv',pose_rows)
    assert not conflicts and min_gap>=2 and min_spring_gap>=2 and min_inner>=24
    # Worst whole-cable journey, including equivalent rotating inertia budget.
    config=(160,1.8,.04*.95,13,.4,.85,.8,2.)
    journey,history=trajectory(config);csv_out('whole_15m_cable_trajectory.csv',history)
    half,_=trajectory(config,dt=.005)
    assert journey['reached'] and half['reached'] and abs(journey['time_s']-half['time_s'])<.03
    rng=np.random.default_rng(20261104);n=200000
    mc=model(rng.uniform(140,160,n),rng.uniform(1.4,1.8,n),.04*rng.uniform(.95,1.05,n),
        rng.uniform(13,17,n),rng.uniform(.4,1.2,n),rng.uniform(.07,.09,n),
        rng.uniform(.85,.90,n),rng.uniform(.8,1,n),equiv_rotating_mass=rng.uniform(0,2,n),mu=rng.uniform(.15,.5,n))
    assert np.min(mc['safety'])>=1.3
    # Formulas are a preliminary geometry/stress screen, not a supplier rating.
    coil=spring_shape(0)
    full=spring_shape(147)
    peak_moment=.04*1.05*(130+17)/2
    stress=32*peak_moment*1000/(math.pi*3**3)*full['stress_correction']
    # Material and mass allocation: keep existing part types; use light pinions.
    pinion_volume=math.pi/4*(51**2-6**2)*7
    pinion_mass=pinion_volume*2.81e-6
    steel_pinion_mass=pinion_volume*7.85e-6
    active_gears=2*math.pi/4*(42**2-8**2)*7*7.85e-6
    rail_mass=4*131*7*16*2.7e-6
    shafts_mass=math.pi/4*8**2*(74*2+104)*7.85e-6
    spring_wire_m=(math.pi*.029*coil['active_turns']+.080)
    spring_mass=2*spring_wire_m*math.pi/4*.003**2*7850
    hub_mass_each=math.pi*(9**2-4**2)*32*2.7e-6
    mass_budget=[
        dict(item='motors',quantity=2,total_kg=.316,source='user confirmed158g each'),
        dict(item='Al707549T pinion envelopes',quantity=2,total_kg=2*pinion_mass,source='specified material and envelope volume'),
        dict(item='steel40T gear envelopes',quantity=2,total_kg=active_gears,source='specified material and envelope volume'),
        dict(item='four Al rails, before integral mounting tabs',quantity=4,total_kg=rail_mass,source='131x7x16 nominal solids'),
        dict(item='three8mm steel shafts',quantity=3,total_kg=shafts_mass,source='74+74+104mm'),
        dict(item='two torsion spring wires',quantity=2,total_kg=spring_mass,source='computed coils plus80mm total leg wire each'),
        dict(item='three Al6061 hubs OD18 ID8 L32',quantity=3,total_kg=3*hub_mass_each,source='specified solid annulus; no lightening pockets'),
        dict(item='remaining wheels,hubs,bearings,enclosures,electronics,mounts,wiring',quantity=0,
             total_kg=1.8-(.316+2*pinion_mass+active_gears+rail_mass+shafts_mass+spring_mass+3*hub_mass_each),
             source='remaining maximum budget, NOT measured mass')]
    csv_out('mass_budget.csv',mass_budget)
    # Minimum gravity contribution from known/made components. Unallocated mass
    # is pessimistically placed at the central joint, contributing no drive weight.
    min_effective_mass=1e9
    for pipe in (140,160):
        _,a,beta=baseline.geometry(165,pipe);uz=2*(math.sqrt((pipe/2)**2-14**2)-30)/165
        motor_factor=1+50.8*uz/a
        gear_factor=1+44*uz/a
        # Use guaranteed root circles, not tip-circle blanks, for gravity credit.
        root_pinion=math.pi*((24.5-1.25)**2-3**2)*7*2.81e-6
        root_wheel_gears=2*math.pi*((20-1.25)**2-4**2)*7*7.85e-6
        effective=.316*motor_factor+2*root_pinion*gear_factor+root_wheel_gears+rail_mass*.5
        effective+=math.pi/4*8**2*148*7.85e-6
        effective+=2*hub_mass_each
        min_effective_mass=min(min_effective_mass,float(effective))
    assert min_effective_mass/1.8>=.4
    spec=dict(status='superseded_incomplete_rolling_model_do_not_use_for_acceptance',
        user_confirmed={'rated_motor_torque_kgf_cm':3,'rated_motor_torque_Nm':TORQUE,'motor_mass_each_kg':.158},
        selected={'arm_axis_mm':165,'wheel_mm':[60,28],'motor_gear_teeth':49,'wheel_gear_teeth':40,
            'module':1,'face_width_mm':7,'center_distance_mm':44.5,'external_ratio':40/49,
            'pinion_material':'7075-T6 provisional, surface/wear and supplier certificate pending',
            'gear_plane_mm':22,'wheel_hub_length_mm':32,'gear_side_bearing_center_mm':29.5,
            'bearing_target_mm':[19,8,6],'center_shaft_mm':[8,104],
            'spring_count':2,'spring_pair_rate_Nm_degree':.040,'spring_rate_acceptance_tolerance':.05,
            'indexed_preload_deg':15,'preload_acceptance_tolerance_deg':2,'opening_stop_deg':130,
            'cable_length_m':15,'complete_bundle_mass_max_g_m':90,'complete_bundle_target_g_m':80,
            'cable_slide_mu_max':.5,'startup_time_s':3,'equivalent_rotating_mass_test_ceiling_kg':2,
            'vehicle_mass_max_kg':1.8,'minimum_reference_motor_torque_fraction':.8,
            'adverse_normal_load_reserve_N':3,'effective_weight_factor_test_range':[.4,1.2]},
        deterministic_corner_count=len(cases),worst_corner=worst,
        maximum_center_normal_N=max(r['normal_center_N'] for r in cases),
        spring_preliminary_geometry=coil,spring_at_max_deflection=full,
        spring_peak_torque_each_Nm=peak_moment,spring_required_proof_torque_each_Nm=1.2*peak_moment,
        spring_peak_corrected_bending_stress_MPa=stress,
        spring_strength_status='NOT PASSED: require supplier material/allowable stress, proof and fatigue test; formulas are screening only',
        spring_body_min_pipe_gap_mm=min_spring_gap,min_spring_inner_diameter_mm=min_inner,
        rail_joint_cutback_mm=20,joint_support_status='integral offsets/legs/bearing seats not yet native-validated',
        motor_wheel_nominal_gap_mm=44.5+6.8-30-18.5,
        motor_wheel_gap_with_declared_0p55mm_stack_mm=44.5+6.8-30-18.5-.55,
        minimum_other_body_pipe_gap_mm=min_gap,modeled_collision_pairs=list(conflicts.values()),
        geometry_samples=len(pose_rows),journey=journey,half_step_journey=half,
        monte_carlo=dict(samples=n,seed=20261104,min_safety=float(np.min(mc['safety'])),
            fraction_above_1p3=float(np.mean(mc['safety']>=1.3)),interpretation='sampled declared bounds, not field reliability'),
        cable_sensitivity=compare,mass_budget=mass_budget,
        pinion_mass_saving_vs_same_steel_blanks_kg=2*(steel_pinion_mass-pinion_mass),
        minimum_effective_drive_mass_bound_kg=min_effective_mass,
        minimum_effective_weight_factor_at_1p8kg=min_effective_mass/1.8,
        required_hardware_acceptance=['complete cable<=90g/m including all wires,rope,jacket and distributed ties',
            'spring pair rate .040Nm/deg within5percent; mounting index15deg within2deg',
            'spring vendor strength/proof/fatigue approval, legs and integral seats CAD checks',
            'measured total vehicle<=1.8kg, wheel/center joint radial rating>=100N',
            'drive at~39rpm, torque calibration and thermal/control verification',
            'native full assembly, real gear teeth and assembly paths'],
        references=[
            {'url':'https://www.acxesspring.com/torsion-spring-rate-force-constant.html','use':'rate per360degrees'},
            {'url':'https://www.acxesspring.com/wire-springs-nomenclature-torsion-springs-nomenclature.html','use':'(N+1)d free-body length allowance'},
            {'url':'https://www.newcombspring.com/resources/torsion-spring-stress','use':'corrected bending stress'},
            {'url':'https://vn.lapp.com/en/products/2170289','use':'example Ethernet cable48g/m; not complete bundle weight'}])
    dump('solution.json',spec)
    # Original files must remain intact. Candidate CAD parts, if any, are separate.
    baseline_manifest=json.loads((baseline.REPO/'cad/solidworks/CURRENT_MODEL.json').read_text(encoding='utf-8-sig'))
    assert all(hashlib.sha256((baseline.REPO/e['path']).read_bytes()).hexdigest()==e['sha256'] for e in baseline_manifest['files'])
    # Before/after graph uses identical conservative load assumptions.
    ds=np.linspace(140,160,201)
    old_normal=2*.029*.9*(baseline.geometry(165,ds)[2]-5)/(baseline.geometry(165,ds)[1]/1000)
    old_capacity=np.minimum(.15*(old_normal+.4*1.8*G-3),2*TORQUE*.8*.8*.85/.03)
    old_demand=15*.12*G*.5+.08*1.8*G+(1.8+2)*.05
    new=model(ds,1.8,.04*.95,13,.4,.09,.85,.8)
    fig,axes=plt.subplots(1,2,figsize=(11,4.5))
    axes[0].plot(ds,old_capacity/old_demand,label='Previous:120g/m, old springs',color='#b33a3a')
    axes[0].plot(ds,new['safety'],label='V2:90g/m, indexed springs',color='#247e52')
    axes[0].axhline(1,color='#999999',ls='--');axes[0].axhline(1.3,color='#247e52',ls=':')
    axes[0].set(xlabel='Pipe ID (mm)',ylabel='Traction / worst-case demand',title='All15m sliding, 3s start, mass-distribution reserve')
    axes[0].legend(fontsize=8);axes[0].grid(alpha=.2)
    axes[1].plot([r['t_s'] for r in history],[r['x_m'] for r in history],color='#247e52')
    axes[1].set(xlabel='Time (s)',ylabel='Travel (m)',title=f'Conservative ideal-control journey: {journey["time_s"]:.1f}s')
    axes[1].grid(alpha=.2);fig.tight_layout();fig.savefig(OUT/'solution_comparison.png',dpi=170);plt.close(fig)
    print(json.dumps(dict(status=spec['status'],worst=worst,journey=journey,spring_gap=min_spring_gap,
        spring_geometry=coil,stress_MPa=stress,proof_torque=spec['spring_required_proof_torque_each_Nm'],
        weight_factor_bound=min_effective_mass/1.8,remaining_mass_budget=mass_budget[-1]['total_kg'],
        cable_sensitivity=compare),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
