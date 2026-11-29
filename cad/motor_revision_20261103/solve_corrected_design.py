"""Final corrected force model: rolling resistance acts at all3 wheel contacts.

Preserves earlier result files as superseded evidence. Native geometry and
hardware qualification remain distinct from a pass in this bounded model.
"""
from __future__ import annotations
import csv,hashlib,itertools,json,math
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import simulate_task_candidate as base
import resolve_traction as v2

OUT=Path(__file__).resolve().parent/'solution_v3'
RATED=.2941995
G=9.81
K=.044
PRELOAD=20.

def calc(pipe,mass,k,pre,wf,eta,tf,jm,crr=.02,cable=.09,mu=.15,acc=.05):
    _,a,beta=base.geometry(165,pipe)
    moment=k*(beta+pre)
    spring_equiv=2*moment/(a/1000)
    center=spring_equiv-(1-wf)*mass*G
    drive=spring_equiv+wf*mass*G
    total=center+drive
    friction=mu*(drive-3) # adverse normal-load reserve
    motor=2*RATED*tf*eta/.03 #45T/45T =1:1
    rolling=crr*total
    drag=15*cable*G*.5
    demand=rolling+drag+(mass+jm)*acc
    capacity=np.minimum(friction,motor)
    return dict(safety=capacity/demand,capacity_N=capacity,demand_N=demand,
        margin_N=capacity-demand,rolling_N=rolling,cable_drag_N=drag,
        center_normal_N=center,drive_normal_N=drive,total_contact_normal_N=total,
        friction_limit_N=friction,motor_limit_N=motor,
        torque_each_Nm=demand*.03/(2*eta),spring_torque_each_Nm=moment/2)

def corners(k=K,pre=PRELOAD,cable=.09,crr=.02):
    rows=[]
    for pipe,mass,kfac,pdelta,wf,eta,tf,jm in itertools.product(
        (140,160),(1.4,1.8),(.95,1.05),(-2,2),(.4,1.2),(.85,.9),(.8,1),(0,2)):
        r=calc(pipe,mass,k*kfac,pre+pdelta,wf,eta,tf,jm,crr=crr,cable=cable)
        rows.append(dict(pipe_mm=pipe,mass_kg=mass,k_factor=kfac,preload_deg=pre+pdelta,
            effective_weight_factor=wf,eta=eta,rated_torque_factor=tf,
            equivalent_rotating_mass_kg=jm,**{key:float(x) for key,x in r.items()}))
    return rows

def dump(name,obj):
    (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,
        default=lambda x:x.item() if isinstance(x,np.generic) else x.tolist()),encoding='utf-8')

def csv_out(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def journey(row,dt=.01):
    x=v=t=0.;hist=[];m=row['mass_kg'];jm=row['equivalent_rotating_mass_kg'];eta=row['eta']
    capacity=row['capacity_N'];rolling=row['rolling_N']
    for step in range(20000):
        target=min(.15,.05*t,math.sqrt(max(0.,2*.05*(10-x))))
        acc=float(np.clip((target-v)/dt,-.05,.05))
        resistance=(x+5)*.09*G*.5+rolling
        force=float(np.clip(resistance+(m+jm)*acc,-capacity,capacity))
        newv=max(0.,v+(force-resistance)/(m+jm)*dt)
        x+=(v+newv)*dt/2;v=newv;t+=dt
        hist.append(dict(t_s=t,x_m=x,speed_m_s=v,drive_force_N=force,
            cable_drag_N=(x+5)*.09*G*.5,rolling_N=rolling,
            motor_torque_each_Nm=abs(force)*.03/(2*eta)))
        if x>=10-1e-4 and v<.001:break
    return dict(reached_10m=x>=10-1e-4,time_s=t,end_distance_m=x,
        peak_speed_m_s=max(r['speed_m_s'] for r in hist),
        peak_torque_each_Nm=max(r['motor_torque_each_Nm'] for r in hist),
        rms_torque_each_Nm=math.sqrt(np.mean([r['motor_torque_each_Nm']**2 for r in hist]))),hist

def main():
    OUT.mkdir(exist_ok=True)
    tested=corners();worst=min(tested,key=lambda r:r['safety'])
    assert worst['safety']>=1.2 and min(r['center_normal_N'] for r in tested)>0
    assert max(r['center_normal_N'] for r in tested)<=100
    csv_out('corrected_corner_cases.csv',tested)
    # Parameter search includes both limiting pipes, both masses and the full
    # corner set. Geometry/stress are evaluated separately for selected design.
    search=[]
    for kval,pre in itertools.product((.035,.038,.040,.042,.044,.046,.048,.050),(0,5,10,15,20,25,30)):
        rs=corners(kval,pre)
        sf=min(r['safety'] for r in rs);nmax=max(r['center_normal_N'] for r in rs)
        search.append(dict(pair_rate_Nm_degree=kval,indexed_preload_degree=pre,
            lowest_safety=sf,highest_center_normal_N=nmax,
            force_feasible=sf>=1.2 and nmax<=100))
    csv_out('parameter_search.csv',search)
    trade=[]
    for lm,rr in itertools.product((.07,.08,.09,.10,.12),(.01,.015,.02,.03,.08)):
        rs=corners(cable=lm,crr=rr)
        trade.append(dict(bundle_mass_g_m=1000*lm,rolling_coefficient=rr,
            lowest_safety=min(r['safety'] for r in rs),
            functional=all(r['safety']>=1 for r in rs)))
    csv_out('cable_and_rolling_tradeoff.csv',trade)
    # Dense posture scan of enlarged45T wheel gears plus reduced motor gears.
    lo=float(base.geometry(165,160)[2]);geometry=[];bad={};min_gap=1e9;spring_gap=1e9
    min_id=1e9;max_body=0.;spring_rows=[]
    for beta in np.linspace(lo,130,451):
        contact_d=2*math.hypot(165*math.cos(math.radians(beta/2))/2+30,14)
        pipe=max(140.,contact_d)
        obs,margins,pairs=base.pose_geometry(165,float(beta),pipe=pipe,
            motor_center_distance=45.,rail_joint_cutback=20,
            wheel_gear_radius=23.5,motor_gear_radius=23.5)
        bgap=min(x for name,x in margins if not name.endswith('_wheel'));min_gap=min(min_gap,bgap)
        center_z=165*math.cos(math.radians(beta/2))/2
        sg=[]
        for pre in (18,22):
            sh=v2.spring_shape(beta+pre,rate_each=K/2)
            # Compare mean-diameter conservation with supplier inner-diameter
            # formula. Use larger OD and smaller ID as a conservative envelope.
            turns=sh['active_turns'];frac=turns/(turns+(beta+pre)/360)
            supplier_id=(29-3)*frac
            od=max(sh['outer_diameter_loaded_mm'],supplier_id+6)
            ident=min(sh['inner_diameter_loaded_mm'],supplier_id)
            y=14.5+sh['body_length_loaded_mm']
            gap=pipe/2-math.hypot(center_z+od/2,y)
            sg.append(gap);spring_gap=min(spring_gap,gap);min_id=min(min_id,ident)
            max_body=max(max_body,sh['body_length_loaded_mm'])
            spring_rows.append(dict(v_angle_deg=beta,preload_deg=pre,deflection_deg=beta+pre,
                outer_envelope_mm=od,inner_envelope_mm=ident,body_length_mm=sh['body_length_loaded_mm'],
                coil_body_pipe_gap_mm=gap))
        for p in pairs:bad[(p['a'],p['b'])]=p
        geometry.append(dict(v_angle_deg=beta,pipe_id_mm=pipe,min_nonwheel_gap_mm=bgap,
            min_spring_body_gap_mm=min(sg),conflicts=len(pairs)))
    assert not bad and min_gap>=2 and spring_gap>=2 and min_id>=24
    csv_out('posture_check.csv',geometry);csv_out('loaded_spring_dimensions.csv',spring_rows)
    trips=[]
    # Everydeterministic corner must complete the ideal10m trajectory, including
    # the5m outside cable sliding. Save extrema to keep output compact.
    for i,row in enumerate(tested):
        result,history=journey(row)
        assert result['reached_10m'] and result['peak_speed_m_s']<=.15000001
        trips.append(dict(case=i,**result))
    worst_trip=max(trips,key=lambda r:r['peak_torque_each_Nm'])
    wr=tested[worst_trip['case']];jr,history=journey(wr);half,_=journey(wr,dt=.005)
    assert half['reached_10m'] and abs(half['time_s']-jr['time_s'])<.03
    csv_out('all_corner_journeys.csv',trips);csv_out('critical_journey.csv',history)
    rng=np.random.default_rng(20261105);n=200000
    mc=calc(rng.uniform(140,160,n),rng.uniform(1.4,1.8,n),K*rng.uniform(.95,1.05,n),
        rng.uniform(18,22,n),rng.uniform(.4,1.2,n),rng.uniform(.85,.9,n),
        rng.uniform(.8,1,n),rng.uniform(0,2,n),crr=rng.uniform(.01,.02,n),
        cable=rng.uniform(.07,.09,n),mu=rng.uniform(.15,.5,n))
    assert min(mc['safety'])>=1.2
    coil=v2.spring_shape(0,rate_each=K/2);loaded=v2.spring_shape(152,rate_each=K/2)
    peak_torque=K*1.05*(130+22)/2
    stress=32*peak_torque*1000/(math.pi*3**3)*loaded['stress_correction']
    # Root-circle material guarantees for the mass-moment lower bound. No
    # pocketing of those cores is allowed without updating this bound.
    pinion_tip=math.pi*((47/2)**2-3**2)*7*2.81e-6
    pinion_core=math.pi*((22.5-1.25)**2-3**2)*7*2.81e-6
    wheel_tip=math.pi*((47/2)**2-4**2)*7*7.85e-6
    wheel_core=math.pi*((22.5-1.25)**2-4**2)*7*7.85e-6
    rail_mass=4*131*7*16*2.7e-6
    hub_mass=math.pi*(9**2-4**2)*32*2.7e-6
    effective_min=1e9
    for pipe in (140,160):
        offset,a,_=base.geometry(165,pipe);uz=2*offset/165
        effective=.316*(1+51.8*uz/a)+2*pinion_core*(1+45*uz/a)+2*wheel_core
        effective+=rail_mass/2+math.pi/4*8**2*148*7.85e-6+2*hub_mass
        effective_min=min(effective_min,effective)
    assert effective_min/1.8>=.4
    original=json.loads((base.REPO/'cad/solidworks/CURRENT_MODEL.json').read_text(encoding='utf-8-sig'))
    assert all(hashlib.sha256((base.REPO/e['path']).read_bytes()).hexdigest()==e['sha256'] for e in original['files'])
    summary=dict(status='bounded_corrected_model_pass_hardware_and_native_assembly_pending',
        supersedes='solution_v2: rolling resistance there used vehicle weight; V3 uses all3 contact normals',
        user_confirmed=dict(motor_rated_torque_Nm=RATED,motor_mass_each_kg=.158),
        selected=dict(arm_axis_mm=165,wheel_mm=[60,28],motor_gear_teeth=45,wheel_gear_teeth=45,
            gear_module=1,gear_width_mm=7,gear_center_mm=45,external_ratio=1,
            pinion_planned_material='7075-T6; wear and actual material verification pending',wheel_gear_planned_material='45steel',
            gear_plane_mm=22,hub_length_mm=32,bearing_envelope_mm=[19,8,6],
            center_shaft_mm=[8,104],enclosure_envelope_mm=[90,62,30],
            spring_count=2,pair_spring_rate_Nm_degree=K,rate_tolerance=.05,
            indexed_preload_degree=PRELOAD,preload_tolerance_degree=2,opening_stop_degree=130,
            complete_bundle_mass_max_g_m=90,complete_bundle_target_g_m=80,
            cable_drag_peak_limit_N=15*.09*G*.5,rolling_coefficient_max=.02,
            soft_start_s=3,equivalent_rotating_mass_test_max_kg=2,
            max_vehicle_mass_kg=1.8,weight_factor_range=[.4,1.2],normal_load_reserve_N=3,
            continuous_motor_torque_fraction_min=.8,pipe_mu_min=.15,
            wheel_radial_rating_min_N=120),
        corner_count=len(tested),minimum_safety=worst['safety'],worst_case=worst,
        max_center_normal_N=max(r['center_normal_N'] for r in tested),
        max_drive_normal_N=max(r['drive_normal_N'] for r in tested),
        max_motor_torque_demand_Nm=max(r['torque_each_Nm'] for r in tested),
        journey=jr,half_step_journey=half,all_corner_journeys_pass=True,
        monte_carlo=dict(samples=n,seed=20261105,minimum_sampled_safety=float(min(mc['safety'])),
            note='coverage within specified assumptions, not field reliability'),
        geometry=dict(poses=len(geometry),min_nonwheel_pipe_gap_mm=min_gap,
            min_spring_body_pipe_gap_mm=spring_gap,min_spring_inner_diameter_mm=min_id,
            max_spring_body_length_mm=max_body,wheel_only_insertion_envelope_mm=base.insertion(165,130),
            flagged_pairs=list(bad.values()),missing=['real spring legs and integral sleeves/seats',
                'real gear teeth','full118-component assembly','actual harness and fastener access']),
        spring_candidate=dict(**coil,rate_each_Nm_degree=K/2,
            peak_torque_each_Nm=peak_torque,required_proof_torque_each_Nm=1.2*peak_torque,
            preliminary_corrected_stress_MPa=stress,
            guide_outer_diameter_target_mm=21.8,
            strength_status='not qualified: supplier material, proof, permanent set, fatigue and legs compliance required'),
        mass=dict(pinion_envelope_each_kg=pinion_tip,wheel_gear_envelope_each_kg=wheel_tip,
            pinion_weight_saving_vs_steel_pair_kg=2*pinion_tip*(7.85/2.81-1),
            effective_drive_mass_lower_bound_kg=effective_min,
            effective_weight_factor_lower_bound_at_1p8kg=effective_min/1.8,
            assembled_mass_status='must weigh<=1.8kg; estimated geometry cannot replace realBOM'),
        hardware_acceptance=['full15m cable startup and running drag peak<=6.62N, or retest design',
            'actual cr from(total contact-normal) test<=0.02; 0.08 does not pass',
            'two calibrated spring curves meet rate/index bounds, proof and fatigue qualified',
            'no extra idler/belt, but integrated spring guides and joint supports must be designed',
            'vehicle<=1.8kg; wheels/joint support rating>=120N; motor thermal and closed-loop test',
            'fullnative assembly rebuild, interference and assembly-path audit'],
        references=[{'url':'https://www.leespring.com/learn-about-torsion-springs','use':'coil shrinkage, axial growth and mandrel support'},
            {'url':'https://www.acxesspring.com/torsion-spring-rate-force-constant.html','use':'rate per360degrees'},
            {'url':'https://www.acxesspring.com/spring-diameter-change.html','use':'supplier ID contraction envelope'},
            {'url':'https://www.newcombspring.com/resources/torsion-spring-stress','use':'bending stress correction'},
            {'url':'https://vn.lapp.com/en/products/2170289','use':'example Ethernet48g/m; not full bundle'}])
    dump('solution.json',summary)
    dump('manufacturing_and_test_inputs.json',dict(selected=summary['selected'],spring=summary['spring_candidate'],acceptance=summary['hardware_acceptance']))
    # Comparison is recalculated with the SAME corrected rolling model.
    pipes=np.linspace(140,160,201)
    old=calc(pipes,1.8,.029*.9,-5,.4,.85,.8,2,crr=.02,cable=.12)
    new=calc(pipes,1.8,K*.95,18,.4,.85,.8,2,crr=.02,cable=.09)
    fig,ax=plt.subplots(1,2,figsize=(11.5,4.5))
    ax[0].plot(pipes,old['safety'],label='Old spring /120g per m',color='#b33a3a')
    ax[0].plot(pipes,new['safety'],label='Corrected V3 /90g per m',color='#247e52')
    ax[0].axhline(1,color='#999999',ls='--');ax[0].axhline(1.2,color='#247e52',ls=':')
    ax[0].set(xlabel='Pipe ID (mm)',ylabel='Traction / total demand',title='All15m sliding; rolling drag uses all3 contacts')
    ax[0].legend(fontsize=8);ax[0].grid(alpha=.2)
    ax[1].plot([r['t_s'] for r in history],[r['x_m'] for r in history],color='#247e52')
    ax[1].set(xlabel='Time (s)',ylabel='Travel (m)',title=f'Ideal-control conservative journey: {jr["time_s"]:.1f}s')
    ax[1].grid(alpha=.2);fig.tight_layout();fig.savefig(OUT/'solution_comparison.png',dpi=170);plt.close(fig)
    print(json.dumps(dict(minimum_safety=worst['safety'],worst=worst,journey=jr,
        nonwheel_gap=min_gap,spring_gap=spring_gap,coils=coil,
        stress=stress,proof_torque=1.2*peak_torque,
        effective_weight_lower_bound=effective_min/1.8,
        max_center_load=summary['max_center_normal_N'],
        max_motor_torque=summary['max_motor_torque_demand_Nm']),indent=2,default=lambda x:float(x)))

if __name__=='__main__':main()
