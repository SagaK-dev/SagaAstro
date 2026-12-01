"""Read-only local catalog inspection and bounded name/ID search."""
from pathlib import Path
from math import isfinite

def inspect_catalog(catalog_path,manifest_path,labels_path=None,*,gaia=False,query="",limit=100):
    from .catalog import load_catalog
    from .sky_labels import load_labels
    if type(gaia) is not bool or not isinstance(query,str) or len(query)>128 or type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid search options")
    if gaia:
        from .gaia import load_gaia
        catalog=load_gaia(catalog_path,manifest_path)
    else:catalog=load_catalog(catalog_path,manifest_path)
    labels=load_labels(labels_path,catalog) if labels_path is not None else None
    names=labels["names"] if labels else {}
    key=query.casefold().strip()
    rows=[];matched=0
    for star in sorted(catalog.stars,key=lambda s:(s.magnitude is None,s.magnitude if s.magnitude is not None else 0,s.id)):
        name=names.get(star.id)
        if key and key not in star.id.casefold() and (name is None or key not in name.casefold()):continue
        matched+=1
        if len(rows)>=limit:continue
        rows.append(dict(id=star.id,name=name,ra_deg=star.ra_deg,dec_deg=star.dec_deg,magnitude=star.magnitude))
    return dict(format_version=1,status="LOCAL_CATALOG_VALIDATED_STRUCTURALLY",
        catalog=catalog.metadata,rows_total=len(catalog.stars),named_count=len(names),
        unnamed_count=len(catalog.stars)-len(names),segments_count=len(labels["segments"]) if labels else 0,
        label_provenance=labels["provenance"] if labels else None,query=query,matched_count=matched,
        results=rows,truncated=matched>len(rows),rights_verified=False,scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalog",type=Path);p.add_argument("manifest",type=Path)
    p.add_argument("--labels",type=Path);p.add_argument("--gaia-dr3",action="store_true")
    p.add_argument("--query",default="");p.add_argument("--limit",type=int,default=100)
    a=p.parse_args()
    try:print(json.dumps(inspect_catalog(a.catalog,a.manifest,a.labels,gaia=a.gaia_dr3,query=a.query,limit=a.limit),ensure_ascii=False,indent=2,allow_nan=False))
    except (OSError,ValueError,TypeError,KeyError) as e:p.exit(1,f"Catalog inspection failed: {e}\n")
if __name__=="__main__":main()
