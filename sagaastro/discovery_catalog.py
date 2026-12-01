"""Convert caller-downloaded HYG v4.1 and optional Western HIP lines locally."""
import csv,json,io
from pathlib import Path
from hashlib import sha256
from math import isfinite
from .verify import _regular,strict_json
from .events import write_json

HYG="https://github.com/astronexus/HYG-Database/tree/main/hyg"
WESTERN="https://github.com/Stellarium/stellarium-skycultures/tree/master/western"

def import_hyg(source,output,*,western=None,max_stars=4000):
    if type(max_stars) is not int or not 8<=max_stars<=5000:raise ValueError("catalog size 8–5000")
    def read(path,limit):
        with _regular(Path(path)).open("rb") as f:raw=f.read(limit+1)
        if len(raw)>limit:raise ValueError("input too large")
        return raw
    raw=read(source,64*1024*1024)
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not {"id","hip","ra","dec","mag","proper","bf"}<=set(reader.fieldnames or ()):raise ValueError("HYG v4.1 columns required")
    stars={};seen=set();rows=0
    for r in reader:
        rows+=1
        if rows>200000:raise ValueError("HYG row limit")
        if None in r or any(v is None for v in r.values()):raise ValueError("malformed HYG row")
        hip=r["hip"].strip()
        if not hip:continue
        if not hip.isdecimal() or int(hip)<1:raise ValueError("invalid HIP ID")
        key="HIP "+str(int(hip))
        if not r["mag"].strip():continue
        ra,dec,mag=float(r["ra"])*15,float(r["dec"]),float(r["mag"])
        if not all(isfinite(v) for v in (ra,dec,mag)) or not 0<=ra<360 or not -90<=dec<=90:raise ValueError("invalid HYG coordinate")
        name=(r["proper"].strip() or r["bf"].strip() or key)
        if len(name)>128 or not name.isprintable():raise ValueError("invalid HYG name")
        # Multiple components sharing a HIP ID cannot be safely disambiguated.
        if key in seen:
            stars.pop(key,None);continue
        seen.add(key);stars[key]=(key,ra,dec,mag,name)
    segments=[];needed=set();omitted=0;western_hash=None
    if western is not None:
        data=read(western,8*1024*1024);western_hash=sha256(data).hexdigest();obj=strict_json(data)
        if not isinstance(obj,dict) or not isinstance(obj.get("constellations"),list) or len(obj["constellations"])>200:raise ValueError("Western index.json constellation array required")
        keys=set()
        for c in obj["constellations"]:
            name=c.get("common_name",{}).get("english") or c.get("id")
            if not isinstance(name,str) or not 1<=len(name)<=128 or not name.isprintable():raise ValueError("invalid constellation name")
            lines=c.get("lines",[])
            if not isinstance(lines,list):raise ValueError("invalid lines")
            for line in lines:
                if not isinstance(line,list) or len(line)>200:raise ValueError("invalid polyline")
                for a,b in zip(line,line[1:]):
                    if type(a) is not int or type(b) is not int:omitted+=1;continue
                    a,b="HIP "+str(a),"HIP "+str(b)
                    if a==b or a not in stars or b not in stars:omitted+=1;continue
                    k=(name,*sorted((a,b)))
                    if k in keys:continue
                    if len(segments)>=2000:raise ValueError("segment budget")
                    keys.add(k);needed.update((a,b));segments.append(dict(name=name,a=a,b=b))
    if len(needed)>max_stars:raise ValueError("catalog cap cannot contain all retained constellation endpoints")
    chosen=[stars[k] for k in sorted(needed)]
    chosen.extend(sorted((s for k,s in stars.items() if k not in needed),key=lambda s:(s[3],s[0]))[:max_stars-len(chosen)])
    if len(chosen)<8:raise ValueError("insufficient unique HIP stars")
    chosen.sort(key=lambda s:s[0])
    buf=io.StringIO(newline="");writer=csv.writer(buf,lineterminator="\n");writer.writerow(("id","ra_deg","dec_deg","magnitude"))
    writer.writerows(s[:4] for s in chosen);data=buf.getvalue().encode("utf-8");digest=sha256(data).hexdigest()
    root=Path(output);root.mkdir(parents=True,exist_ok=False)
    (root/"stars.csv").write_bytes(data)
    write_json(root/"manifest.json",dict(name="HYG v4.1 local HIP subset",version="4.1-user-supplied",source_url=HYG,license="CC BY-SA 4.0",frame="ICRS",epoch="J2000.0",sha256=digest))
    write_json(root/"labels.json",dict(format_version=1,catalog_sha256=digest,source="HYG v4.1 / "+WESTERN if western is not None else "HYG v4.1 / "+HYG,
        license="HYG CC BY-SA 4.0; Western text/data CC BY-SA (see supplied source)" if western is not None else "CC BY-SA 4.0",
        names={s[0]:s[4] for s in chosen},segments=segments))
    report=dict(format_version=1,source_sha256=sha256(raw).hexdigest(),western_sha256=western_hash,source_url=HYG,
        western_url=WESTERN if western is not None else None,license="Retain attribution and applicable ShareAlike on derived data",
        input_version="CALLER_SUPPLIED_V4_1_NOT_AUTHENTICATED",catalog_sha256=digest,stars=len(chosen),segments=len(segments),omitted_segments=omitted,
        proper_motion="NOT_MODELED",rights_verified=False)
    write_json(root/"import-report.json",report)
    return report

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("hyg",type=Path);p.add_argument("output",type=Path);p.add_argument("--western",type=Path);p.add_argument("--max-stars",type=int,default=4000)
    a=p.parse_args()
    try:print(json.dumps(import_hyg(a.hyg,a.output,western=a.western,max_stars=a.max_stars),indent=2))
    except (OSError,ValueError,TypeError,KeyError) as e:p.exit(1,f"Import failed: {e}\n")
if __name__=="__main__":main()
