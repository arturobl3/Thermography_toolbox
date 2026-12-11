"""Hole diameters at the drilled (back) face from the phone photo of the whole ring.

    .venv/bin/python -m analysis.depth_contrast.hole_diameters_photo

data/sample_photos/PXL_20261209_150715946.jpg shows all 32 holes (~20 px/mm). The phone was
not parallel to the ring, so: hole blobs are matched to the layout slots, a perspective map
(homography) from the engraved layout (back_mm) to the photo is fitted on all hole centres,
each rim (strongest face-to-hole step along 180 rays) is mapped back onto the ring plane and a
circle fitted there in mm. The map's scale rests on the engraved positions; it is corrected to
the ruler-measured ring width (24.9 mm, see CLAUDE.md) by measuring the ring width on the same
plane (RING_MM / median width). Limits: ~1 px blur (+0.05 mm on the 0.5 mm holes versus the
microscope), and on the 3 mm holes the camera sees into the hole obliquely, so some rim points
fall on the wall or the bright bottom (+-0.2 mm; D3-s1's fit fails low and is flagged).

Output: docs/experiments/2026-12-06_depth_contrast_drilling/hole_diameters_photo.json
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage, optimize

REPO = Path(__file__).resolve().parents[2]
PHOTO = REPO / "data" / "sample_photos" / "PXL_20261209_150715946.jpg"
OUT = REPO / "docs" / "experiments" / "2026-12-06_depth_contrast_drilling" / "hole_diameters_photo.json"
RING_MM = 24.9
BAD_FIT = {"D3-s1"}
PHOTO_IMG = ImageOps.exif_transpose(Image.open(PHOTO)).convert("RGB")


def main():
    rgb=np.asarray(PHOTO_IMG,float)
    R,G,B=rgb[...,0],rgb[...,1],rgb[...,2]
    gray=rgb.mean(2)
    ring=(R-B)>-5                       # cream/white vs blue mat
    ring=ndimage.binary_opening(ring,iterations=3); ring=ndimage.binary_fill_holes(ring)
    lab,n=ndimage.label(ring); sizes=ndimage.sum(ring,lab,range(1,n+1)); ring=lab==(1+int(np.argmax(sizes)))
    ring=ndimage.binary_fill_holes(ring)
    # holes: darker than the local face
    bg=ndimage.median_filter(gray,size=61)
    dark=(bg-gray)>18
    dark&=ndimage.binary_erosion(ring,iterations=25)
    dark=ndimage.binary_opening(dark,iterations=1)
    lab,n=ndimage.label(dark)
    objs=ndimage.find_objects(lab); cands=[]
    for i,sl in enumerate(objs):
        m=lab[sl]==i+1; a=m.sum()
        if a<30: continue
        cy,cx=ndimage.center_of_mass(m); h=sl[0].stop-sl[0].start; w=sl[1].stop-sl[1].start
        cands.append(dict(x=cx+sl[1].start,y=cy+sl[0].start,area=int(a),h=h,w=w))
    print(len(cands),"candidates")


    F=3072/1100
    C=cands
    def on_ring(c):
        x,y=c["x"]/F,c["y"]/F
        if y<300 or y>1230: return False
        if y > 1270-(240/330)*(x-515): return False      # Thorlabs card
        return 25<c["area"]<9000 and 0.5<c["h"]/max(c["w"],1)<2
    C=[c for c in C if on_ring(c)]
    C.sort(key=lambda c:-c["area"]); keep=[]
    for c in C:
        if all(np.hypot(c["x"]-k["x"],c["y"]-k["y"])>max(30,0.9*np.sqrt(k["area"])) for k in keep): keep.append(c)
    P=np.array([[c["x"],c["y"]] for c in keep]); print(len(P),"hole blobs on the ring")
    H=json.load(open("docs/experiments/2026-12-06_depth_contrast_drilling/holes_as_drilled.json"))["holes"]
    L=json.load(open("docs/experiments/2026-12-06_depth_contrast_drilling/hole_layout.json"))["holes"]
    Lb={h["id"]:h["back_mm"] for h in L}
    ids=[h["id"] for h in H]; lay={h["id"]:h["layout_id"] for h in H}
    X=np.array([Lb[lay[i]] for i in ids])
    def homog(src,dst):
        A=[]
        for (x,y),(u,v) in zip(src,dst):
            A.append([x,y,1,0,0,0,-u*x,-u*y,-u]); A.append([0,0,0,x,y,1,-v*x,-v*y,-v])
        _,_,Vt=np.linalg.svd(np.array(A)); return Vt[-1].reshape(3,3)
    def apply(Hm,p): q=np.c_[p,np.ones(len(p))]@Hm.T; return q[:,:2]/q[:,2:]
    # initial guess: the two large dark through holes at the bottom (3 mm T and 2 mm T)
    t3=np.array([535,1188])*F; t2=np.array([565,1090])*F
    a,b=X[ids.index("D3-s1")],X[ids.index("D2-s1")]
    za,zb=complex(*a),complex(*b); wa,wb=complex(*t3),complex(*t2)
    s=(wb-wa)/(zb-za); m=lambda p: np.array([[ (s*(complex(*q)-za)+wa).real,(s*(complex(*q)-za)+wa).imag] for q in p])
    Y=m(X)
    for it in range(8):
        d=np.hypot(Y[:,None,0]-P[None,:,0],Y[:,None,1]-P[None,:,1]); j=d.argmin(1); ok=d[np.arange(len(Y)),j]<(60 if it<3 else 30)
        Hm=homog(X[ok],P[j[ok]]); Y=apply(Hm,X)
    d=np.hypot(Y[:,None,0]-P[None,:,0],Y[:,None,1]-P[None,:,1]); j=d.argmin(1); r=d[np.arange(len(Y)),j]
    print("matched",int((r<30).sum()),"of 32; residual median",np.median(r).round(1),"px")
    out={i:dict(x=float(P[j[k],0]) if r[k]<30 else float(Y[k,0]), y=float(P[j[k],1]) if r[k]<30 else float(Y[k,1]), found=bool(r[k]<30)) for k,i in enumerate(ids)}
    pos=out

    rgb=np.asarray(PHOTO_IMG,float)
    g=ndimage.gaussian_filter(rgb.mean(2),1.0); blu=ndimage.gaussian_filter(rgb[...,2]-rgb[...,0],1.0)

    H=json.load(open("docs/experiments/2026-12-06_depth_contrast_drilling/holes_as_drilled.json"))["holes"]
    L={h["id"]:h for h in json.load(open("docs/experiments/2026-12-06_depth_contrast_drilling/hole_layout.json"))["holes"]}
    info={h["id"]:h for h in H}
    def homog(src,dst):
        A=[]
        for (x,y),(u,v) in zip(src,dst):
            A.append([x,y,1,0,0,0,-u*x,-u*y,-u]); A.append([0,0,0,x,y,1,-v*x,-v*y,-v])
        _,_,Vt=np.linalg.svd(np.array(A)); M=Vt[-1].reshape(3,3); return M/M[2,2]
    def ap(M,p): p=np.atleast_2d(p); q=np.c_[p,np.ones(len(p))]@M.T; return q[:,:2]/q[:,2:]
    def edge_pts(xc,yc,R,nray=180):
        pts=[]
        for ph in np.linspace(0,2*np.pi,nray,endpoint=False):
            r=np.arange(0.5*R,1.6*R,0.25); x=xc+r*np.cos(ph); y=yc+r*np.sin(ph)
            p=ndimage.map_coordinates(g,[y,x],order=1); gr=np.gradient(p); k=int(np.argmax(gr))
            pts.append((xc+r[k]*np.cos(ph), yc+r[k]*np.sin(ph)))
        return np.array(pts)
    def circ(p,q0=None):
        f=lambda q: np.hypot(p[:,0]-q[0],p[:,1]-q[1])-q[2]
        if q0 is None: q0=[p[:,0].mean(),p[:,1].mean(),np.hypot(p[:,0]-p[:,0].mean(),p[:,1]-p[:,1].mean()).mean()]
        q=optimize.least_squares(f,q0,loss="soft_l1",f_scale=0.05*q0[2]+1e-3).x; r=f(q)
        k=np.abs(r)<3*1.4826*np.median(np.abs(r))+1e-9
        q=optimize.least_squares(f,q,loss="soft_l1",f_scale=0.05*q0[2]+1e-3).x if k.all() else optimize.least_squares(lambda q:(np.hypot(p[k,0]-q[0],p[k,1]-q[1])-q[2]),q).x
        return q, np.hypot(p[:,0]-q[0],p[:,1]-q[1])-q[2]
    ids=list(pos)
    X=np.array([L[info[i]["layout_id"]]["back_mm"] for i in ids])
    Y=np.array([[pos[i]["x"],pos[i]["y"]] for i in ids])
    found=np.array([pos[i]["found"] for i in ids])
    M=homog(X[found],Y[found])
    res={}
    for it in range(2):
        for k,i in enumerate(ids):
            D=info[i]["diameter_mm"]; c=ap(M,X[k])[0] if it==0 and not found[k] else Y[k]
            s=np.linalg.norm(ap(M,X[k]+[0.5,0])-ap(M,X[k]-[0.5,0]))   # px per mm here
            R=0.6*D*s
            for _ in range(3):
                p=edge_pts(c[0],c[1],R); q,_=circ(p); c=q[:2]; R=q[2]
            Y[k]=c; res[i]=p
        M=homog(X,Y)          # refit the perspective map on the refined centres
    Minv=np.linalg.inv(M)
    rows=[]
    for k,i in enumerate(ids):
        pm=ap(Minv,res[i])           # rim points on the ring plane, mm
        q,r=circ(pm)
        # ellipse on the plane for ovality
        e=optimize.least_squares(lambda e: np.hypot(*(np.array([[np.cos(e[4]),np.sin(e[4])],[-np.sin(e[4]),np.cos(e[4])]])@(pm-e[:2]).T)/np.array([[e[2]],[e[3]]]))-1,[q[0],q[1],q[2],q[2],0],loss="soft_l1",f_scale=0.03).x
        a,b=sorted([abs(e[2]),abs(e[3])])[::-1]
        h=info[i]
        rows.append(dict(id=i,D=h["diameter_mm"],lig="thru" if h["through"] else h["ligament_mm"],d=2*q[2],dmaj=2*a,dmin=2*b,rough=float(np.std(r)),
                         resid_mm=float(np.hypot(*(ap(Minv,Y[k])[0]-X[k])))))
    # ring width check on the plane: march radially from each 3 mm / 0.5 mm hole outwards and inwards in the image
    cen_front=np.array([294.26796281/3.5334598362421685,-217.80855931/3.5334598362421685]); W=640/3.5334598362421685
    cen=np.array([W-cen_front[0],cen_front[1]])
    widths=[]
    for k,i in enumerate(ids):
        u=(X[k]-cen)/np.linalg.norm(X[k]-cen); ts=np.arange(-20,20,0.02)
        P=ap(M,X[k][None]+ts[:,None]*u[None]); v=ndimage.map_coordinates(blu,[P[:,1],P[:,0]],order=1)
        v=ndimage.uniform_filter1d(v,15); inside=v<0.5*(np.median(v[np.abs(ts)<3])+30)
        m0=np.argmin(np.abs(ts)); a=m0; b=m0
        while a>0 and inside[a-1]: a-=1
        while b<len(ts)-1 and inside[b+1]: b+=1
        if a>0 and b<len(ts)-1: widths.append((i,ts[b]-ts[a]))

    k = RING_MM / float(np.median([w for _, w in widths]))
    print(f"ring width on the layout plane {RING_MM / k:.2f} mm -> scale correction x{k:.4f}")
    for r in rows:
        for key in ("d", "dmaj", "dmin"):
            r[key] = round(r[key] * k, 4)
        r["rough"] = round(r["rough"] * k, 4)
        r["bad_fit"] = r["id"] in BAD_FIT
    summ = {}
    for Dn in (3.0, 2.0, 1.0, 0.5):
        d = np.array([r["d"] for r in rows if r["D"] == Dn and not r["bad_fit"]])
        summ[f"{Dn:g}"] = {"n": int(len(d)), "mean_mm": round(float(d.mean()), 3), "sd_mm": round(float(d.std(ddof=1)), 3),
                           "range_mm": [round(float(d.min()), 3), round(float(d.max()), 3)]}
        print(f"nominal {Dn:>3g} mm: {d.mean():.2f} +- {d.std(ddof=1):.2f} mm (n {len(d)}; {d.min():.2f}-{d.max():.2f})")
    for r in sorted(rows, key=lambda r: (-r["D"], r["id"])):
        print(f"  {r['id']:8} lig {str(r['lig']):>6}  {r['d']:.2f} mm  (ellipse {r['dmaj']:.2f} x {r['dmin']:.2f})" + ("  BAD FIT" if r["bad_fit"] else ""))
    json.dump({"photo": str(PHOTO.relative_to(REPO)), "scale_correction": k, "holes": rows, "summary": summ}, open(OUT, "w"), indent=1)
    print(OUT)


if __name__ == "__main__":
    main()
