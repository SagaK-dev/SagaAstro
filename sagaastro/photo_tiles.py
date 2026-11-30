"""Native-pixel overlapping tiles; local thresholds, no global equivalence claim."""
from dataclasses import asdict
from math import isfinite
from .stars import extract_sources
from .photo_streaks import extract_streaks

def extract_tiled(image,*,tile_size=1024,halo=128,point_delta=8.,line_delta=12.,max_results=1000):
    if type(tile_size) is not int or not 256<=tile_size<=2048 or type(halo) is not int or not 32<=halo<=512 or halo>tile_size//2:
        raise ValueError("invalid tile/halo bounds")
    if type(max_results) is not int or not 1<=max_results<=1000:raise ValueError("invalid result cap")
    if not all(isfinite(v) and v>0 for v in (point_delta,line_delta)):raise ValueError("invalid thresholds")
    h,w=image.shape[:2]
    if not 1<=w*h<=48_000_000:raise ValueError("invalid native raster")
    ntiles=((w+tile_size-1)//tile_size)*((h+tile_size-1)//tile_size)
    if ntiles>1024:raise ValueError("tile count exceeds limit")
    points=[];lines=[];tiles=[];boundary_rejected=0;global_truncated=False
    for y in range(0,h,tile_size):
        for x in range(0,w,tile_size):
            x1=min(w,x+tile_size);y1=min(h,y+tile_size)
            l=max(0,x-halo);t=max(0,y-halo);r=min(w,x1+halo);b=min(h,y1+halo)
            patch=image[t:b,l:r]
            p=extract_sources(patch,min_delta=point_delta,max_sources=1000)
            s=extract_streaks(patch,min_delta=line_delta,max_candidates=1000)
            tile=dict(core=[x,y,x1,y1],expanded=[l,t,r,b],point_status=p["status"],line_status=s["status"],
                      point_threshold_adu=p["threshold_adu"],line_threshold_adu=s["threshold_adu"],
                      point_truncated=p["truncated"],line_truncated=s["truncated"],accepted_points=0,accepted_lines=0)
            for source in p["sources"]:
                q=asdict(source);q["x"]+=l;q["y"]+=t
                if x<=q["x"]<x1 and y<=q["y"]<y1:
                    points.append(q);tile["accepted_points"]+=1
            for q in s["candidates"]:
                cx,cy=q["center_xy"];cx+=l;cy+=t
                if q["edge_touching"]:
                    # A component cut by any patch edge cannot be asserted
                    # complete. Count per tile (not unique physical events).
                    boundary_rejected+=1
                    continue
                if not (x<=cx<x1 and y<=cy<y1):continue
                q=dict(q,center_xy=[cx,cy],axis_endpoints_xy=[[u+l,v+t] for u,v in q["axis_endpoints_xy"]])
                lines.append(q);tile["accepted_lines"]+=1
            # Bound retained rows across tiles; retain the global top K by
            # the same deterministic ordering used in the final report.
            if len(points)>max_results or len(lines)>max_results:global_truncated=True
            points.sort(key=lambda q:(-q['flux_adu'],q['y'],q['x']))
            lines.sort(key=lambda q:(-q['length_px'],*q['center_xy']))
            del points[max_results:];del lines[max_results:]
            tiles.append(tile)
    points.sort(key=lambda q:(-q["flux_adu"],q["y"],q["x"]))
    lines.sort(key=lambda q:(-q["length_px"],*q["center_xy"]))
    unresolved=sum(t["point_status"]!="POINT_SOURCE_CANDIDATES" or t["line_status"]!="LINEAR_FEATURE_CANDIDATES" for t in tiles)
    truncated=global_truncated or any(t["point_truncated"] or t["line_truncated"] for t in tiles)
    return points[:max_results],lines[:max_results],dict(method="OVERLAPPING_NATIVE_TILES_LOCAL_THRESHOLDS",
        tiles=tiles,tile_size=tile_size,halo=halo,unresolved_tiles=unresolved,
        boundary_line_rejections=boundary_rejected,truncated=truncated,
        completeness="NOT_ESTABLISHED",global_threshold_equivalence="NOT_ESTABLISHED",
        coordinate_convention="ZERO_BASED_SOURCE_PIXEL_CENTERS")
