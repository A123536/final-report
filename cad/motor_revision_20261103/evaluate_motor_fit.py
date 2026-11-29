"""Reproducible geometric screening, separate from original CAD and simulation outputs.

Source motor dimensions: user-supplied product drawing; L=24 confirmed by user.
This is a clearance/kinematic calculation, not FEA or a manufacturing approval.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
AUDIT = HERE / "audit"


def geometry(pipe_d: float, wheel_d: float, width: float = 28.0):
    radial = math.sqrt((pipe_d / 2) ** 2 - (width / 2) ** 2) - wheel_d / 2
    h = 2 * radial
    half_base = math.sqrt(150**2 - h**2)
    angle = math.degrees(2 * math.acos(h / 150))
    return radial, half_base, angle


def insertion_envelope(wheel_d: float, angle: float = 125.0, width: float = 28.0):
    radial = 150 * math.cos(math.radians(angle / 2)) / 2 + wheel_d / 2
    return 2 * math.hypot(radial, width / 2)


def main():
    AUDIT.mkdir(parents=True, exist_ok=True)
    spec = {
        "units": "mm", "source": "user product drawing, 2026-11-03",
        "gearbox_length": 24.0, "gearbox_length_confirmed_by_user": True,
        "gearbox_diameter": 37.0, "motor_diameter": 32.7,
        "motor_length": 21.7, "encoder_diameter": 33.8, "encoder_length": 13.8,
        "body_stack_length": 59.5, "front_extension_from_flange": 21.2,
        "shaft_diameter": 6.0, "eccentricity": 6.8,
        "boss_diameter": 11.95, "boss_projection": 6.0,
        "shaft_exposed_length_from_boss": 15.2,
        "d_flat_length": 12.0, "d_flat_thickness": 5.5,
        "mounting_thread": "6x M3", "mounting_pcd": 31.0,
        "mounting_thread_depth": None,
        "stock_bracket": {"width":40, "height":47, "base_depth":40,
                          "thickness":1.5, "pcd":31, "face_holes":6,
                          "face_hole_diameter":3.1, "base_pattern":[30,24],
                          "base_hole_diameter":3.4, "center_slot_width":13},
        "unknowns": ["motor M3 permissible engagement/thread depth",
                     "purchased wheel width, tread profile and hub interface",
                     "stock bracket exact bend radius and central slot full length",
                     "manufacturing tolerances, material and loads for new support"]
    }
    (AUDIT / "motor_input.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    rows=[]
    for wheel_d in (60.,65.):
        for pipe_d in (140.,150.,160.):
            radial, half_base, angle=geometry(pipe_d,wheel_d)
            direct_best_gap=32.5+6.8-(wheel_d/2+18.5)
            idler_best_gap=57.5+6.8-(wheel_d/2+18.5)
            envelope=insertion_envelope(wheel_d)
            rows.append(dict(pipe_id_mm=pipe_d,wheel_d_mm=wheel_d,assumed_width_mm=28,
                wheel_axis_radial_mm=radial,wheelbase_mm=2*half_base,v_angle_deg=angle,
                stop_range_pass=90<=angle<=125,insertion_envelope_mm=envelope,
                insertion_radial_clearance_mm=(140-envelope)/2,
                target_motor_rpm_at_0p15ms=0.15/(math.pi*wheel_d/1000)*60*1.6,
                direct_best_case_planar_gap_mm=direct_best_gap,
                inline_idler_best_case_planar_gap_mm=idler_best_gap))
    with (AUDIT / "wheel_comparison.csv").open("w",newline="",encoding="utf-8-sig") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    # Verify contact equation and insertion geometry against independent inverse forms.
    for r in rows:
        radius=r["wheel_axis_radial_mm"]+r["wheel_d_mm"]/2
        assert abs(math.hypot(radius,14)-r["pipe_id_mm"]/2)<1e-8
        assert abs(2*r["wheel_axis_radial_mm"]-150*math.cos(math.radians(r["v_angle_deg"]/2)))<1e-8
    current=json.loads((REPO / "cad/solidworks/CURRENT_MODEL.json").read_text(encoding="utf-8-sig"))
    integrity=[]
    for entry in current["files"]:
        path=REPO / entry["path"]
        actual=hashlib.sha256(path.read_bytes()).hexdigest()
        integrity.append({"path":entry["path"],"matches_selected_baseline":actual==entry["sha256"]})
    assert all(r["matches_selected_baseline"] for r in integrity)
    (AUDIT / "baseline_integrity.json").write_text(json.dumps(integrity,ensure_ascii=False,indent=2),encoding="utf-8")
    result={"status":"review_required", "model":"analytic envelopes, not FEA",
            "assumptions":["wheel width 28 mm is an unmeasured baseline assumption",
                           "parallel motor and wheel axes with overlapping axial intervals",
                           "idler gap calculation tests motor/wheel pair only; rails/bays/supports unvalidated"],
            "wheel_choice":"retain 60 mm nominal pending actual wheel dimensions",
            "reason":"65 mm offers less insertion clearance and worsens motor/wheel overlap",
            "stock_bracket_choice":"do not approve stock 40x40x47 bracket from bolt pattern alone",
            "direct_drive_pair":"incompatible with motor/wheel envelopes in present axial layout",
            "minimum_local_alternative":"one idler gear per drive module plus engineered support; needs scope decision",
            "results":rows,"original_files_verified":len(integrity)}
    (AUDIT / "fit_summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    # Size-only feasibility screening. Tooth count/module, link length and stops retained.
    # Use deliberately optimistic placement of the body on the pipe centerline.
    # For every admissible wheel D, even maximum eccentric relief leaves all three
    # cylindrical body sections intersecting the wheel's swept disk in projection.
    # Consequently, the contiguous motor stack must lie axially outside the wheel.
    sweep=[]
    for wi in range(140,281,5):
        width=wi/10
        for di in range(400,701,5):
            diameter=di/10
            angles=[geometry(d,diameter,width)[2] for d in (140,150,160)]
            stops=all(90<=a<=125 for a in angles)
            projection_gap=39.3-(diameter/2+16.35) # smallest body radius; generous bound
            outward_max_y=width/2+2+59.5
            # Far end radius is >=16.9 in the more favorable direction.
            optimistic_pipe_radius=math.hypot(outward_max_y,16.9)
            axial_bypass_pass=optimistic_pipe_radius<=68 # 2 mm pipe clearance
            feasible=stops and (projection_gap>=2 or axial_bypass_pass)
            sweep.append(dict(wheel_d_mm=diameter,wheel_width_mm=width,
                stop_range_pass=stops,optimistic_projected_gap_mm=projection_gap,
                optimistic_axial_bypass_outer_radius_mm=optimistic_pipe_radius,
                passes_necessary_conditions=feasible))
    with (AUDIT / "size_only_screening.csv").open("w",newline="",encoding="utf-8-sig") as f:
        writer=csv.DictWriter(f,fieldnames=list(sweep[0]));writer.writeheader();writer.writerows(sweep)
    result["size_only_screening"]={
        "sample_count":len(sweep),"wheel_d_range_mm":[40,70],"wheel_width_range_mm":[14,28],
        "clearance_criteria_mm":{"motor_wheel":2,"motor_pipe":2},
        "passes_necessary_conditions":sum(r["passes_necessary_conditions"] for r in sweep),
        "scope":"m1 25T/40T retained; L150 links and 90-125deg stops retained; true motor sizes retained",
        "optimism":"best eccentric orientation and body centered radially; ignores other obstacles",
        "conclusion":"no feasible size-only candidate in screened range; fails necessary conditions even before rail/bay checks",
        "out_of_scope":"tooth counts/module, new transmission topology, shorter purchased motor, wholesale link/stop changes"
    }
    assert result["size_only_screening"]["passes_necessary_conditions"]==0
    # Also screen changes of purchased gear specifications, still at exactly 1.6:1.
    # These are replacement-part candidates, not edits of the current gear envelopes.
    gear_trials=[]
    for diameter,width in ((60,28),(65,28),(63.5,28),(64.5,14)):
        for pinion in range(20,81,5):
            wheel_teeth=pinion*8//5
            for module in (.5,.8,1.,1.25,1.5):
                for face_width in (4.,5.,7.):
                    center=module*(pinion+wheel_teeth)/2
                    planar_gap=center+6.8-(diameter/2+18.5)
                    radial=geometry(140,diameter,width)[0]
                    gear_radius=module*(wheel_teeth+2)/2
                    # Minimum possible gear far-edge y while clearing the tire by 0.5 mm.
                    far_y=width/2+.5+face_width
                    gear_clearance=70-math.hypot(radial+gear_radius,far_y)
                    insertion_clear=(140-insertion_envelope(diameter,width=width))/2
                    necessary=planar_gap>=2 and gear_clearance>=2 and insertion_clear>=2
                    gear_trials.append(dict(wheel_d_mm=diameter,wheel_width_mm=width,
                        pinion_teeth=pinion,wheel_gear_teeth=wheel_teeth,module=module,
                        gear_face_width_mm=face_width,center_distance_mm=center,
                        optimistic_motor_wheel_gap_mm=planar_gap,
                        minimum_gear_pipe_gap_mm=gear_clearance,
                        insertion_radial_clearance_mm=insertion_clear,
                        passes_pairwise_necessary_conditions=necessary))
    with (AUDIT / "replacement_gear_screening.csv").open("w",newline="",encoding="utf-8-sig") as f:
        writer=csv.DictWriter(f,fieldnames=list(gear_trials[0]));writer.writeheader();writer.writerows(gear_trials)
    result["replacement_gear_screening"]={"sample_count":len(gear_trials),
        "passing_pairwise_candidates":[r for r in gear_trials if r["passes_pairwise_necessary_conditions"]],
        "warning":"pairwise necessary conditions only; supports, rails, bays, strength and true gears not validated"}
    (AUDIT / "fit_summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    fig,axes=plt.subplots(1,2,figsize=(11,4.8))
    for wd,color in ((60,"#2678b6"),(65,"#d37d25")):
        subset=[r for r in rows if r["wheel_d_mm"]==wd]
        axes[0].plot([r["pipe_id_mm"] for r in subset],[r["v_angle_deg"] for r in subset],"o-",label=f"D{wd}, W28 assumed",color=color)
    axes[0].axhline(125,color="crimson",linestyle="--",label="125 deg opening stop")
    axes[0].set(xlabel="Pipe inner diameter (mm)",ylabel="V angle (deg)",title="Link length retained at 150 mm")
    axes[0].legend(fontsize=8);axes[0].grid(alpha=.2)
    ax=axes[1]
    for wd,col,y in ((60,"#2678b6",0),(65,"#d37d25",-75)):
        ax.add_patch(plt.Circle((0,y),wd/2,fill=False,color=col,lw=2))
        ax.add_patch(plt.Circle((32.5+6.8,y),18.5,fill=False,color="crimson",lw=2))
        ax.plot([0,32.5],[y,y],"k:");ax.plot(32.5,y,"kx")
        ax.text(-29,y+33,f"D{wd}: best-case overlap {wd/2+18.5-39.3:.1f} mm",fontsize=9)
    ax.set(aspect="equal",xlim=(-36,64),ylim=(-114,45),xlabel="Distance in wheel plane (mm)",title="Direct 25T/40T pair, most favorable eccentricity")
    ax.text(-32,-112,"Red: D37 housing; crosses: shaft axes",fontsize=8)
    fig.tight_layout();fig.savefig(AUDIT/"wheel_motor_screening.png",dpi=170);plt.close(fig)
    print(json.dumps({"baseline_intact":len(integrity),"rows":len(rows),"direct_best_gaps_mm":[-9.2,-11.7],
                      "insertion_radial_clearance_mm":[(w,(140-insertion_envelope(w))/2) for w in (60,65)]},indent=2))


if __name__=="__main__":
    main()
