"""End-to-end synthetic real-coordinate object and raster-chord measurements.

HYG stars, Astropy built-in planets, historical ISS TLE and illustrative Orion
chords. Truth is generated before discovery from the known camera pose.
Shared ephemeris/orbit models mean this is not independent physical validation.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import timedelta,timezone
from math import tan,radians,sqrt,dist
from time import perf_counter
from .catalog_stress import EXPECTED_SOURCE_SHA256,EXPECTED_SUBSET_SHA256,HYG_REVISION,HYG_URL
from .discovery_catalog import import_hyg
from .catalog import load_catalog,predict
from .sky_labels import load_labels
from .optics import Orientation,horizontal_to_enu,enu_to_horizontal
from .ephemeris import solar_system
from .satellite import load_tle,satellite_direction
from .discovery import discover_photo,render_selection
from .discovery_evaluation import score_photo,counts,KINDS
from .astronomy import _utc
from .events import write_json

L1="1 25544U 98067A   19343.69339541  .00001764  00000-0  38792-4 0  9991"
L2="2 25544  51.6439 211.2001 0007417  17.6667  85.6398 15.50103472202482"
# Explicit illustrative Orion pattern, not official IAU boundaries.
ORION=((27989,25336),(27989,26727),(25336,25930),(26727,26311),
       (26311,25930),(26727,27366),(25930,24436),(27366,24436))
ORION_NAME="Orion (illustrative chords)"
PLANETS=("mercury","venus","mars","jupiter","saturn")

def rival_tle(line,norad="99999"):
    """Synthetic indistinguishable orbit under a different ID; not a real TLE."""
    body=line[:2]+norad+line[7:68]
    return body+str(sum(int(c) if c.isdigit() else 1 if c=="-" else 0 for c in body)%10)

def distinct_rival(site,epoch,reference):
    """Artificial 15-degree plane change; fit direction at one fixed epoch.

    Fixture construction uses orbit geometry only, not image solver outputs.
    All subsequent test epochs are fixed before running discovery.
    """
    import numpy as np
    from scipy.optimize import least_squares
    orientation=Orientation(reference["azimuth_deg"],reference["altitude_deg"])
    basis=np.asarray(orientation.basis())
    line1=rival_tle(L1)
    def lines(v):
        raan,anomaly=v
        body=L2[:8]+f"{66.6439:8.4f}"+L2[16:17]+f"{raan%360:8.4f}"+L2[25:43]+f"{anomaly%360:8.4f}"+L2[51:]
        return line1,rival_tle(body)
    def residual(v):
        s,_=load_tle(*lines(v));row=satellite_direction(s,epoch,**site)
        if row["status"]!="PREDICTED":raise ValueError("invalid synthetic rival direction")
        q=basis@np.asarray(horizontal_to_enu(row["azimuth_deg"],row["altitude_deg"]))
        return np.r_[q[:2],q[2]-1.]
    # Explicit finite differences larger than the TLE quantization step.
    def jac(v):
        return np.column_stack([(residual(v+e)-residual(v-e))/.02 for e in (np.array([.01,0]),np.array([0,.01]))])
    fit=least_squares(residual,[211.2001,85.6398],jac=jac,
        bounds=([151.2001,25.6398],[271.2001,145.6398]),max_nfev=60,
        ftol=1e-9,xtol=1e-9,gtol=1e-9)
    error=float(np.linalg.norm(residual(fit.x)))
    if error>0.0005:raise ValueError("synthetic rival crossing construction failed")
    l1,l2=lines(fit.x)
    return dict(name="Artificial distinct-plane rival",line1=l1,line2=l2,
        source="Synthetic TLE with 15 degree inclination change; direction matched at fixed epoch; not a real satellite"),error

def summarize(cases,policy):
    result={}
    for kind in KINDS:
        rows=[c["scores"][policy]["by_kind"][kind] for c in cases]
        errors=[e for r in rows for e in r["position_errors_source_px"]]
        result[kind]=dict(identity=counts(*(sum(r["identity"][k] for r in rows) for k in ("tp","fp","fn"))),
            identity_and_position=counts(*(sum(r["identity_and_position"][k] for r in rows) for k in ("tp","fp","fn"))),
            position_error=dict(count=len(errors),rms_px=sqrt(sum(e*e for e in errors)/len(errors)) if errors else None,max_px=max(errors,default=None)))
    edge_rows=[e for c in cases for e in c["scores"][policy]["reviewed_pattern_edges"]]
    errors=[v for e in edge_rows for v in e["position_errors_source_px"]]
    result["PATTERN_EDGES"]=dict(metrics=counts(*(sum(e["metrics"][k] for e in edge_rows) for k in ("tp","fp","fn"))),
        reviewed_patterns=len(edge_rows),position_error=dict(count=len(errors),rms_px=sqrt(sum(e*e for e in errors)/len(errors)) if errors else None,max_px=max(errors,default=None)))
    return result

def benchmark(source,output):
    import numpy as np
    import cv2
    from PIL import Image
    from astropy.time import Time
    from importlib.metadata import version
    japan=dict(latitude_deg=35.,longitude_deg=138.,height_m=0.)
    pacific=dict(latitude_deg=-25.,longitude_deg=159.,height_m=0.)
    sat,tle_sha=load_tle(L1,L2)
    st=Time(2458827.362605,format="jd",scale="utc").to_datetime(timezone=timezone.utc)
    sd=satellite_direction(sat,st,**pacific)
    if sd["status"]!="PREDICTED" or sd["altitude_deg"]<=15:raise ValueError("historical ISS fixture not above horizon")
    # Fixed historical night, select a visible planet using the generator only.
    # Predeclared historical nights including opposition-season fields.
    # Selection depends only on target/horizon geometry, not solver results.
    dates=("2019-12-10","2020-07-14","2020-10-14","2022-12-08")
    times=[_utc(day+"T12:00:00Z")+timedelta(hours=i) for day in dates for i in (0,3,6,9)]
    choices=[]
    for t in times:
        bodies=solar_system(t,**japan,bodies=("sun",)+PLANETS)["bodies"]
        if bodies[0]["altitude_deg"]<-12:choices.extend((b["altitude_deg"],t,b) for b in bodies[1:])
    if not choices:raise ValueError("no dark historical fixture epoch")
    _,pt,planet=max(choices,key=lambda x:x[0])
    if planet["altitude_deg"]<15:raise ValueError("planet fixture not above horizon")
    ot=_utc("2019-12-10T15:00:00Z")
    with TemporaryDirectory() as d:
        root=Path(d);catdir=root/"catalog";provenance=import_hyg(source,catdir,max_stars=4000)
        if provenance["source_sha256"]!=EXPECTED_SOURCE_SHA256 or provenance["catalog_sha256"]!=EXPECTED_SUBSET_SHA256:
            raise ValueError("pinned HYG hash mismatch")
        cat=load_catalog(catdir/"stars.csv",catdir/"manifest.json")
        ids={"HIP "+str(i) for edge in ORION for i in edge}
        orion_refs={r["id"]:r for r in predict(cat,ot,**japan,max_stars=5000)["stars"] if r["id"] in ids}
        if set(orion_refs)!=ids or min(r["altitude_deg"] for r in orion_refs.values())<5:raise ValueError("Orion fixture endpoints unavailable")
        center=enu_to_horizontal(np.mean([horizontal_to_enu(r["azimuth_deg"],r["altitude_deg"]) for r in orion_refs.values()],axis=0))
        labels_file=root/"orion.json";write_json(labels_file,dict(format_version=1,catalog_sha256=cat.metadata["sha256"],
            source="Explicit illustrative Orion chords; HYG v4.1 HIP identities",license="Fixture definition",names={},
            segments=[dict(name=ORION_NAME,a="HIP "+str(a),b="HIP "+str(b)) for a,b in ORION]))
        labels=load_labels(labels_file,cat)
        cases=[];sequence_frames={};w,h=640,480;cx,cy=(w-1)/2,(h-1)/2
        def run(name,site,t,az,alt,fov,roll,seed,*,target=None,path_dirs=None,exposure=None,window=0,with_object=True,pattern=False,unknown_fov=False,near_star_only=None,competing_tle=False,extra_tles=()):
            basis=np.asarray(Orientation(az,alt,roll).basis());f=w/(2*tan(radians(fov)/2))
            def pixel(row):
                x,y,z=basis@np.asarray(horizontal_to_enu(row["azimuth_deg"],row["altitude_deg"]))
                if z<=0:return None
                return [float(cx+f*x/z),float(cy+f*y/z)]
            def inside(p,margin=0):return p is not None and margin<=p[0]<w-margin and margin<=p[1]<h-margin
            truth=[];positions=[];target_path=[pixel(r) for r in path_dirs] if path_dirs else []
            if target_path and not all(inside(p,20) for p in target_path):raise ValueError("moving fixture outside frame")
            if len(target_path)>1 and dist(target_path[0],target_path[-1])<15:raise ValueError("trail fixture too short")
            rng=np.random.default_rng(seed);yy,xx=np.indices((h,w));img=np.clip(rng.normal(10,1.4,(h,w))+4*xx/w,0,255)
            refs=predict(cat,t,**site,max_stars=5000)["stars"]
            # Render all reviewed Orion endpoints, then fill with bright stars.
            if pattern:refs=sorted(refs,key=lambda r:r["id"] not in ids)
            by_id={}
            for r in refs:
                p=pixel(r)
                if r["altitude_deg"]<3 or not inside(p,15):continue
                if any(dist(p,q)<12 for q in positions+target_path):continue
                positions.append(p);by_id[r["id"]]=p
                truth.append(dict(key="STAR:"+r["id"],feature="POINT",coordinates=p))
                x,y=p;img+=(195-4*len(positions))*np.exp(-((xx-x)**2+(yy-y)**2)/4)
                if len(positions)==24:break
            if len(positions)<12:raise ValueError("insufficient reference stars")
            if pattern:
                if not ids<=set(by_id):raise ValueError("Orion stars not all rendered")
                truth.append(dict(key="CONSTELLATION:"+ORION_NAME,feature="PATTERN_EDGES",
                    coordinates=[dict(a=e["a"],b=e["b"],points=[by_id[e["a"]],by_id[e["b"]]]) for e in labels["segments"]]))
            if near_star_only is not None:
                # Adversarial negative: actual catalog star inside the wide
                # satellite gate, no satellite rendered. Not solver-derived.
                ref=next(r for r in refs if r["id"]==near_star_only)
                p=pixel(ref)
                if not inside(p,15) or not 0<dist(p,target_path[0])<5:raise ValueError("expected nearby star fixture")
                x,y=p;img+=185*np.exp(-((xx-x)**2+(yy-y)**2)/4)
                truth.append(dict(key="STAR:"+near_star_only,feature="POINT",coordinates=p))
            if with_object and target:
                if len(target_path)==1:
                    x,y=target_path[0];img+=185*np.exp(-((xx-x)**2+(yy-y)**2)/4)
                    truth.append(dict(key=target,feature="POINT",coordinates=target_path[0]))
                else:
                    img=np.rint(img).astype(np.uint8)
                    for a,b in zip(target_path,target_path[1:]):cv2.line(img,tuple(map(round,a)),tuple(map(round,b)),210,2)
                    truth.append(dict(key=target,feature="LINE",coordinates=[target_path[0],target_path[-1]]))
            image_path=root/(name+".png")
            Image.fromarray(np.clip(np.rint(img),0,250).astype(np.uint8)).save(image_path)
            sats=[dict(name="Historical ISS fixture",line1=L1,line2=L2,source="Astropy satellite-coordinate documentation example")] if target and target.startswith("SATELLITE:") else []
            before,after=window if isinstance(window,tuple) else (window,window)
            if competing_tle:
                sats.append(dict(name="Synthetic identical-orbit rival",line1=rival_tle(L1),line2=rival_tle(L2),
                    source="Artificial adversarial fixture, not a real satellite"))
            sats.extend(extra_tles)
            start=t-timedelta(seconds=before);end=t+timedelta(seconds=after)
            started=perf_counter()
            image,r=discover_photo(image_path,cat,labels if pattern else None,**site,start_utc=start,end_utc=end,
                horizontal_fov=None if unknown_fov else fov,azimuth_deg=az,azimuth_tolerance_deg=45,satellites=sats,exposure_s=exposure)
            elapsed=perf_counter()-started
            scores={policy:score_photo(r,truth,point_gate=5.,line_gate=8.,include_sampled=sampled)
                    for policy,sampled in (("strict",False),("including_sampled",True))}
            selected=[x["key"] for x in r["items"] if x["status"] in ("GEOMETRIC_POINT_CANDIDATE","GEOMETRIC_LINE_CANDIDATE","PATTERN_CANDIDATE","SAMPLED_POINT_COINCIDENCE")]
            overlay=render_selection(image,r,selected)
            cases.append(dict(case=name,source_sha256=r["source_sha256"],site=site,true_utc=t.isoformat(),
                supplied_start=start.isoformat(),supplied_end=end.isoformat(),actual_fov_deg=fov,supplied_fov_deg=None if unknown_fov else fov,
                actual_roll_deg=roll,exposure_s=exposure,truth=truth,status=r["status"],elapsed_host_s=elapsed,
                scores=scores,overlay_changed=bool(np.any(overlay!=render_selection(image,r,[]))),
                moving=[x for x in r.get("moving_diagnostics",[]) if x["key"]==target or ((competing_tle or extra_tles) and x["kind"]=="SATELLITE")],
                patterns=[x for x in r["items"] if x["kind"]=="CONSTELLATION"],
                long_window=r.get("satellite_long_window")))
            if name.startswith(("sequence-","iss-long-","distinct-")):sequence_frames[name]=r
        key="BODY:"+planet["name"]
        run("planet-exact",japan,pt,planet["azimuth_deg"],planet["altitude_deg"],55.,12.,301,target=key,path_dirs=[planet])
        run("planet-window",japan,pt,planet["azimuth_deg"],planet["altitude_deg"],55.,-14.,302,target=key,path_dirs=[planet],window=300,unknown_fov=True)
        run("planet-absent",japan,pt,planet["azimuth_deg"],planet["altitude_deg"],55.,12.,303,target=key,path_dirs=[planet],with_object=False)
        sk="SATELLITE:25544"
        run("iss-point",pacific,st,sd["azimuth_deg"],sd["altitude_deg"],60.,5.,304,target=sk,path_dirs=[sd],exposure=.01)
        trail=[satellite_direction(sat,st+timedelta(seconds=15*i/4),**pacific) for i in range(-2,3)]
        if any(r["status"]!="PREDICTED" for r in trail):raise ValueError("unavailable historical trail")
        run("iss-trail",pacific,st,sd["azimuth_deg"],sd["altitude_deg"],60.,5.,305,target=sk,path_dirs=trail,exposure=15.)
        run("iss-absent",pacific,st,sd["azimuth_deg"],sd["altitude_deg"],60.,5.,306,target=sk,path_dirs=[sd],exposure=.01,with_object=False)
        run("iss-near-star-only",pacific,st,sd["azimuth_deg"],sd["altitude_deg"],60.,5.,312,
            target=sk,path_dirs=[sd],exposure=.01,with_object=False,near_star_only="HIP 67494")
        # Retain the original ambiguous fixture; add a fixed temporal offset,
        # not a selection based on whether discovery happens to pass.
        for offset,seed in ((20,308),(40,309),(60,310)):
            t=st+timedelta(seconds=offset);d=satellite_direction(sat,t,**pacific)
            if d["status"]!="PREDICTED" or d["altitude_deg"]<=15:raise ValueError("offset ISS fixture not above horizon")
            run(f"iss-point-offset-{offset}s",pacific,t,d["azimuth_deg"],d["altitude_deg"],60.,5.,seed,
                target=sk,path_dirs=[d],exposure=.01)
            if offset==40:
                run("iss-absent-offset-40s",pacific,t,d["azimuth_deg"],d["altitude_deg"],60.,5.,311,
                    target=sk,path_dirs=[d],exposure=.01,with_object=False)
        run("orion",japan,ot,center["azimuth_deg"],center["altitude_deg"],45.,-9.,307,pattern=True)
        # Use true midpoint +/-2 s, not exact time or copied camera orientation.
        # Fixed offsets are retained regardless of outcome.
        for offset,roll,seed in ((20,-8,320),(40,11,321),(60,21,322)):
            t=st+timedelta(seconds=offset);d=satellite_direction(sat,t,**pacific)
            run(f"sequence-{offset}",pacific,t,d["azimuth_deg"],d["altitude_deg"],60.,roll,seed,
                target=sk,path_dirs=[d],window=2)
            if offset==40:
                run("sequence-absent-40",pacific,t,d["azimuth_deg"],d["altitude_deg"],60.,roll,323,
                    target=sk,path_dirs=[d],window=2,with_object=False)
        # Deliberately asymmetric, off-grid true times; the same target is
        # not at the center of the supplied interval. No solver-based selection.
        t=st+timedelta(seconds=40);d=satellite_direction(sat,t,**pacific)
        for name,window,seed,present in (("iss-long-30min",(901.37,898.63),330,True),
                ("iss-long-2h",(1733.13,5466.87),331,True),
                ("iss-long-2h-absent",(1733.13,5466.87),332,False)):
            run(name,pacific,t,d["azimuth_deg"],d["altitude_deg"],60.,5.,seed,target=sk,path_dirs=[d],window=window,with_object=present)
        # Two additional independently solved photos of the same pass,
        # mixed 30 min / 2 h / 4 h windows with different camera rolls.
        for offset,window,roll,seed in ((20,(703.31,1096.69),-8,340),
                (60,(4133.17,10266.83),21,341)):
            t=st+timedelta(seconds=offset);d=satellite_direction(sat,t,**pacific)
            run(f"iss-long-sequence-{offset}",pacific,t,d["azimuth_deg"],d["altitude_deg"],60.,roll,seed,
                target=sk,path_dirs=[d],window=window)
        t=st+timedelta(seconds=40);d=satellite_direction(sat,t,**pacific)
        run("iss-long-rival",pacific,t,d["azimuth_deg"],d["altitude_deg"],60.,5.,342,
            target=sk,path_dirs=[d],window=(901.37,898.63),competing_tle=True)
        long_cases=[c for c in cases if c["case"].startswith("iss-long-") and c["case"]!="iss-long-rival"]
        long_tests=[]
        for c in long_cases:
            expected=0 if c["case"].endswith("absent") else 1
            metric=c["scores"]["including_sampled"]["by_kind"]["SATELLITE"]["identity_and_position"]
            strict=c["scores"]["strict"]["by_kind"]["SATELLITE"]["identity_and_position"]
            audit=c["long_window"]
            passed=(c["status"]=="CANDIDATE_LIST_AVAILABLE" and audit is not None and
                    audit["coarse_total"]<=4096 and audit["refined_total"]<=1024 and
                    not audit["any_refinement_truncated"] and metric["tp"]==expected and metric["fp"]==0 and strict["tp"]==strict["fp"]==0)
            long_tests.append(dict(case=c["case"],passed=passed,expected=expected,metrics=metric,audit=audit))
        from .satellite_sequence import correlate_satellite_sequence
        good=[sequence_frames[f"sequence-{n}"] for n in (20,40,60)]
        bad=[good[0],sequence_frames["sequence-absent-40"],good[2]]
        sequence_tests=[]
        for name,reports,gaps,want in (
            ("rough_time_three_photos",good,[[19,21],[19,21]],"UNIQUE_SAMPLED_SEQUENCE_CANDIDATE"),
            ("absent_middle",bad,[[19,21],[19,21]],"NO_COMPLETE_SAMPLED_SEQUENCE"),
            ("incompatible_cadence",good,[[2,4],[2,4]],"NO_COMPLETE_SAMPLED_SEQUENCE"),
            ("reversed_order",list(reversed(good)),[[19,21],[19,21]],"NO_COMPLETE_SAMPLED_SEQUENCE")):
            audit=correlate_satellite_sequence(reports,dict(adjacent_gap_s=gaps))
            passed=audit["status"]==want and (want!="UNIQUE_SAMPLED_SEQUENCE_CANDIDATE" or audit["candidate_keys"]==[sk])
            sequence_tests.append(dict(case=name,expected=want,passed=passed,audit=audit))
        wide=[sequence_frames[n] for n in ("iss-long-sequence-20","iss-long-2h","iss-long-sequence-60")]
        wide_absent=[wide[0],sequence_frames["iss-long-2h-absent"],wide[2]]
        wide_rival=[wide[0],sequence_frames["iss-long-rival"],wide[2]]
        for name,reports,gaps,want in (
            ("long_mixed_30min_2h_4h",wide,[[19,21],[19,21]],"UNIQUE_SAMPLED_SEQUENCE_CANDIDATE"),
            ("long_absent_middle",wide_absent,[[19,21],[19,21]],"NO_COMPLETE_SAMPLED_SEQUENCE"),
            ("long_wrong_cadence",wide,[[2,4],[2,4]],"NO_COMPLETE_SAMPLED_SEQUENCE"),
            ("long_reverse_order",list(reversed(wide)),[[19,21],[19,21]],"NO_COMPLETE_SAMPLED_SEQUENCE"),
            ("long_competing_orbit_middle",wide_rival,[[19,21],[19,21]],"NO_COMPLETE_SAMPLED_SEQUENCE")):
            audit=correlate_satellite_sequence(reports,dict(adjacent_gap_s=gaps))
            passed=audit["status"]==want and (want!="UNIQUE_SAMPLED_SEQUENCE_CANDIDATE" or audit["candidate_keys"]==[sk])
            sequence_tests.append(dict(case=name,expected=want,passed=passed,audit=audit))
        rival_case=next(c for c in cases if c["case"]=="iss-long-rival")
        rival_statuses={x["key"]:x["status"] for x in rival_case["moving"]}
        rival_audit=rival_case["long_window"]
        rival_pass=(rival_statuses=={sk:"AMBIGUOUS_MOVING_ASSOCIATION","SATELLITE:99999":"AMBIGUOUS_MOVING_ASSOCIATION"}
            and rival_audit is not None and rival_audit["coarse_total"]<=4096 and rival_audit["refined_total"]<=1024
            and not rival_audit["any_refinement_truncated"]
            and rival_case["scores"]["including_sampled"]["by_kind"]["SATELLITE"]["identity_and_position"]["fp"]==0)
        long_tests.append(dict(case="iss-long-rival",passed=rival_pass,expected="TWO_AMBIGUOUS_IDENTICAL_ORBIT_IDS",
            statuses=rival_statuses,audit=rival_audit))
        crossing=st+timedelta(seconds=40)
        rival,crossing_error=distinct_rival(pacific,crossing,satellite_direction(sat,crossing,**pacific))
        rival_sat,rival_sha=load_tle(rival["line1"],rival["line2"])
        geometry=[]
        for offset,roll,seed in ((20,-8,350),(40,11,351),(60,21,352)):
            t=st+timedelta(seconds=offset);d=satellite_direction(sat,t,**pacific)
            q=satellite_direction(rival_sat,t,**pacific)
            angular=float(np.degrees(np.arccos(np.clip(np.dot(horizontal_to_enu(d["azimuth_deg"],d["altitude_deg"]),
                horizontal_to_enu(q["azimuth_deg"],q["altitude_deg"])),-1,1))))
            geometry.append(dict(offset_s=offset,angular_separation_deg=angular))
            run(f"distinct-{offset}",pacific,t,d["azimuth_deg"],d["altitude_deg"],60.,roll,seed,
                target=sk,path_dirs=[d],window=2,extra_tles=[rival])
        distinct=[sequence_frames[f"distinct-{n}"] for n in (20,40,60)]
        # With only the ambiguous crossing as evidence there is no anchor.
        # Retain independent positive and wrong-cadence cases.
        audit=correlate_satellite_sequence(distinct,dict(adjacent_gap_s=[[19,21],[19,21]]))
        distinct_statuses=[{x["key"]:x["status"] for x in r["items"] if x["kind"]=="SATELLITE"} for r in distinct]
        want="UNIQUE_ANCHORED_SAMPLED_COMPETITION_CANDIDATE"
        passed=(audit["status"]==want and audit["candidate_keys"]==[sk] and
            distinct_statuses[1][sk]==distinct_statuses[1]["SATELLITE:99999"]=="AMBIGUOUS_MOVING_ASSOCIATION")
        sequence_tests.append(dict(case="distinct_plane_crossing",expected=want,passed=passed,audit=audit,
            frame_statuses=distinct_statuses,geometry=geometry,rival_tle_sha256=rival_sha,rival_tle=rival,crossing_direction_residual=crossing_error))
        wrong=correlate_satellite_sequence(distinct,dict(adjacent_gap_s=[[2,4],[2,4]]))
        sequence_tests.append(dict(case="distinct_plane_wrong_cadence",expected="NO_COMPLETE_SAMPLED_SEQUENCE",
            passed=wrong["status"]=="NO_COMPLETE_SAMPLED_SEQUENCE" and not wrong["candidate_keys"],audit=wrong))
        result=dict(format_version=1,fixture="REAL_COORDINATE_SYNTHETIC_OBJECTS_NOT_OBSERVED_SKY",
            catalog_import=provenance,reference_url=HYG_URL,reference_revision=HYG_REVISION,
            planet_fixture_selection=dict(dates=list(dates),hours_utc=[12,15,18,21],minimum_altitude_deg=15,maximum_sun_altitude_deg=-12,selected_planet=planet["name"],selected_utc=pt.isoformat(),selected_altitude_deg=planet["altitude_deg"]),
            tle_sha256=tle_sha,tle_source="Astropy satellite-coordinate documentation example",
            software={k:version(k) for k in ("astropy","astropy-iers-data","sgp4","numpy","scipy","opencv-python","Pillow")},
            cases=cases,aggregates={p:summarize(cases,p) for p in ("strict","including_sampled")},
            sequence_tests=sequence_tests,sequence_regression="PASS" if all(s["passed"] for s in sequence_tests) else "FAIL",
            long_window_tests=long_tests,long_window_regression="PASS" if all(s["passed"] for s in long_tests) else "FAIL",
            truth_independence="SHARED_EPHEMERIS_AND_ORBIT_MODELS_NOT_INDEPENDENT",scientific_validity="NOT_ESTABLISHED",
            acceptance="MEASUREMENT_ONLY",position_scope="ORIGINAL_RASTER_PIXELS")
        write_json(output,result)
        return result

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("hyg",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();r=benchmark(a.hyg,a.output)
    print(json.dumps(dict(aggregates=r["aggregates"],sequence_regression=r["sequence_regression"],sequence_tests=r["sequence_tests"],long_window_tests=r["long_window_tests"],long_window_regression=r["long_window_regression"],cases=[dict(case=c["case"],status=c["status"],
        strict={k:v["identity_and_position"] for k,v in c["scores"]["strict"]["by_kind"].items()},
        sampled={k:v["identity_and_position"] for k,v in c["scores"]["including_sampled"]["by_kind"].items()},
        edges=c["scores"]["strict"]["reviewed_pattern_edges"],
        moving=[dict(key=m["key"],status=m["status"],point_diagnostics=m.get("point_association_diagnostics"),
            association=m.get("association"),window_search=m.get("window_search")) for m in c["moving"]]) for c in r["cases"]]),indent=2))
    return 0 if r["sequence_regression"]==r["long_window_regression"]=="PASS" else 1
if __name__=="__main__":raise SystemExit(main())

