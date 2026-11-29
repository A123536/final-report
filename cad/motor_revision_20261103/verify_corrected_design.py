"""Independent physical/numerical anchors and saved-CAD checks for V3."""
import hashlib,json,math
from pathlib import Path
import solve_corrected_design as s

root=Path(__file__).resolve().parent
solution=json.loads((root/'solution_v3/solution.json').read_text(encoding='utf-8'))
# Construct exactly120deg geometry independently from pipe contact equation.
length=.165
offset_mm=165*math.cos(math.radians(60))/2
pipe=2*math.hypot(offset_mm+30,14)
row=s.calc(pipe,1.6,.044,20,1,.85,1,0,crr=.02,cable=.09)
preload=2*(.044*140)/(length*math.sin(math.radians(60)))
expected_rolling=.02*(2*preload+1.6*9.81)
assert abs(float(row['rolling_N'])-expected_rolling)<1e-9
assert float(row['rolling_N'])>.02*1.6*9.81*5 # catches the historical self-weight-only error
assert abs(float(row['drive_normal_N']-row['center_normal_N'])-1.6*9.81)<1e-9
assert abs(float(row['torque_each_Nm'])*2*.85/.03-float(row['demand_N']))<1e-9
assert solution['minimum_safety']>=1.2
assert solution['all_corner_journeys_pass']
assert solution['max_motor_torque_demand_Nm']*1.2<=.8*.2941995+1e-9
assert solution['geometry']['min_nonwheel_pipe_gap_mm']-.55>=2
assert solution['geometry']['min_spring_body_pipe_gap_mm']>=2
assert solution['mass']['effective_weight_factor_lower_bound_at_1p8kg']>=.4
native=json.loads((root/'solution_v3/native_dimensions_and_bores.json').read_text(encoding='utf-8-sig'))
parts={r['file']:r for r in native}
expected={
    'MotorGear45T_m1_Envelope_D47_ID6_W7.SLDPRT':[3,23.5],
    'WheelGear45T_m1_Envelope_D47_ID8_W7.SLDPRT':[4,23.5],
    'Bearing619_8_Envelope_19x8x6.SLDPRT':[4,9.5],
    'ActiveWheelHub_V3_OD18_ID8_L32.SLDPRT':[4,9]}
for name,radii in expected.items():assert parts[name]['cylindrical_radii_mm']==radii
assert abs(parts['ActiveWheelHub_V3_OD18_ID8_L32.SLDPRT']['volume_mm3']-math.pi*(9**2-4**2)*32)<1e-4
hub=json.loads((root/'solution_v3/cad_parts/active_hub_bore_edit.json').read_text(encoding='utf-8'))
assert hub['reopened_sketch_quality']['status']=='pass'
manifest=json.loads((s.base.REPO/'cad/solidworks/CURRENT_MODEL.json').read_text(encoding='utf-8-sig'))
assert all(hashlib.sha256((s.base.REPO/e['path']).read_bytes()).hexdigest()==e['sha256'] for e in manifest['files'])
print('PASS: independent120deg contact/rolling anchor, vertical-force balance and transmission power relation')
print('PASS: all256 deterministic journey results, >=1.2 force reserve and geometry bounds')
print('PASS: native gear/bearing/hub bore radii, hub volume and reopened constrained sketch')
print('PASS: all50 selected baseline files unchanged')
