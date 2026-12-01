"""Actual named overlay worker on virtual display using synthetic sky."""
import tempfile,time,tkinter as tk,json,hashlib
from pathlib import Path
from PIL import Image
import numpy as np
from sagaastro.photo_gui import PhotoWindow
from sagaastro.config import defaults
from sagaastro.astronomy import horizontal_to_icrs
from sagaastro.optics import Orientation,enu_to_horizontal
from sagaastro.distortion import DistortedCamera

def main():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);utc="2020-01-01T00:00:00Z"
        cfg=defaults();cfg["site"].update(latitude_deg=35.,longitude_deg=138.,elevation_m=0.)
        snap=dict(profile_id="fixture",revision=1,config=cfg)
        c=DistortedCamera(180,100,100);o=Orientation(120,40,10)
        y,x=np.indices((200,200));image=np.full((200,200),5.,dtype=float);rows=["id,ra_deg,dec_deg,magnitude"]
        for i,(px,py) in enumerate([(25,30),(75,45),(140,25),(170,65),(25,115),(85,110),(150,130),(70,175),(155,175)]):
            image+=180*np.exp(-((x-px)**2+(y-py)**2)/4)
            h=enu_to_horizontal(o.camera_to_enu(c.pixel_to_ray(px,py)))
            q=horizontal_to_icrs(h["azimuth_deg"],h["altitude_deg"],utc,35,138,0)
            rows.append(f'{i},{q["ra_deg"]},{q["dec_deg"]},2')
        source=p/"sky.png";Image.fromarray(image.astype(np.uint8)).save(source)
        data=("\n".join(rows)+"\n").encode();digest=hashlib.sha256(data).hexdigest()
        (p/"stars.csv").write_bytes(data)
        (p/"manifest.json").write_text(json.dumps(dict(name="synthetic",version="1",source_url="fixture",license="fixture",frame="ICRS",epoch="J2000.0",sha256=digest)))
        (p/"model.json").write_text(json.dumps(dict(camera=dict(focal_px=180,cx=100,cy=100),orientation=dict(azimuth_deg=120,altitude_deg=40,roll_deg=10))))
        (p/"labels.json").write_text(json.dumps(dict(format_version=1,catalog_sha256=digest,source="fixture",license="fixture",names={"0":"Fixture A","1":"Fixture B"},segments=[dict(name="Fixture",a="0",b="1")])))
        root=tk.Tk();root.withdraw()
        try:
            win=PhotoWindow(root,snap);win.source.set(str(source));win.output.set(str(p));win.utc.set(utc)
            for var,name in ((win.catalog,"stars.csv"),(win.manifest,"manifest.json"),(win.model,"model.json"),(win.labels,"labels.json")):var.set(str(p/name))
            win.bodies.set("moon mars");win.start()
            deadline=time.monotonic()+45
            while win.pending and time.monotonic()<deadline:root.update();time.sleep(.03)
            assert not win.pending and "CONSISTENT" in win.status.get(),win.status.get()
            assert win.preview is not None
            out=list(p.glob("photo-*/photo-report.json"));assert len(out)==1
            r=json.loads(out[0].read_text());assert r["named_overlay"]["file"]=="named-overlay.png"
            assert r["astronomy"]["named_predictions"]["stars"][0]["name"]=="Fixture A"
            assert r["astronomy"]["named_predictions"]["model_basis"]=="FITTED_MODEL_NOT_CALIBRATED"
            win.destroy()
            from sagaastro.catalog_gui import CatalogWindow
            browser=CatalogWindow(root)
            for var,name in ((browser.catalog,"stars.csv"),(browser.manifest,"manifest.json"),(browser.labels,"labels.json")):var.set(str(p/name))
            browser.query.set("fixture");browser.start();deadline=time.monotonic()+15
            while browser.pending and time.monotonic()<deadline:root.update();time.sleep(.03)
            assert not browser.pending and "9 catalog rows; 2 named" in browser.status.get(),browser.status.get()
            assert len(browser.table.get_children())==2
            browser.destroy()
            print("CATALOG_GUI_SMOKE_PASS")
        finally:root.destroy()
    print("NAMED_SKY_GUI_SMOKE_PASS")
if __name__=="__main__":main()
