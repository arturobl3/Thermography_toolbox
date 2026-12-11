"""Hole diameters at the drilled (back) face from the microscope close-ups in data/sample_photos.

    .venv/bin/python -m analysis.depth_contrast.hole_diameters

Each close-up (IMG_025..028) has the calibration slide's coordinate cross (0.1 mm divisions)
lying on the face next to the holes. Scale per image: the minor-tick period along both arms
(their mean; the two agree within 0.7 %). Rim per hole: along 360 rays from the centre, the
strongest face-to-hole intensity step, then a robust circle fit (and an ellipse for ovality);
the edge rms measures how ragged (chipped) the rim is. Holes in the photos are not identified
by slot; results are grouped by nominal diameter.

Outputs: docs/experiments/2026-12-06_depth_contrast_drilling/hole_diameters.json and
data/figures/depth_contrast/hole_diameters/fit_IMG_0xx.jpg (fitted circles drawn on the photos).
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage, optimize

REPO = Path(__file__).resolve().parents[2]
D = str(REPO / "data" / "sample_photos") + "/"
OUT = REPO / "data" / "figures" / "depth_contrast" / "hole_diameters"
DOC = REPO / "docs" / "experiments" / "2026-12-06_depth_contrast_drilling" / "hole_diameters.json"
LINES={  # approximate centre lines of the tick bands: (x0,y0),(x1,y1)
 "IMG_025":{"h":((20,968),(1880,968)),"v":((904,20),(904,850))},
 "IMG_026":{"h":((20,882),(1880,607)),"v":((838,20),(938,640))},
 "IMG_027":{"h":((160,742),(1880,565)),"v":((1092,20),(1132,520))},
 "IMG_028":{"h":((160,722),(1880,560)),"v":((1112,20),(1142,520))},
}
def samp(img,p,u,n,t,o):
    P=p[None]+t[:,None]*u[None]+o*n[None]; return ndimage.map_coordinates(img,[P[:,1],P[:,0]],order=1)
def scale(img,p0,p1,P0=10.05):
    p0,p1=np.array(p0,float),np.array(p1,float); L=np.linalg.norm(p1-p0); best=None
    for da in np.radians(np.arange(-2,2.01,0.1)):
        d=(p1-p0)/L; c,s=np.cos(da),np.sin(da); u=np.array([c*d[0]-s*d[1],s*d[0]+c*d[1]]); n=np.array([-u[1],u[0]])
        t=np.arange(0,L,0.25)
        for o in np.arange(-30,31,3.0):
            y=samp(img,p0,u,n,t,o); y=y-ndimage.uniform_filter1d(y,int(3*P0/0.25))
            Ps=P0*np.linspace(0.9,1.1,201); A=np.abs(np.exp(-2j*np.pi*t[None]/Ps[:,None])@y)
            k=int(np.argmax(A))
            if best is None or A[k]>best[0]: best=(A[k],Ps[k],u,n,o)
    _,P,u,n,o=best
    # refine: tick minima, linear + quadratic fit
    t=np.arange(0,L,0.1); y=samp(img,p0,u,n,t,o); y=ndimage.gaussian_filter1d(y-ndimage.uniform_filter1d(y,int(3*P/0.1)),3)
    mins=[i for i in range(1,len(y)-1) if y[i]<y[i-1] and y[i]<=y[i+1] and y[i]<-0.2*np.std(y)]
    sel=[]
    for i in mins:
        if not sel or t[i]-t[sel[-1]]>0.6*P: sel.append(i)
        elif y[i]<y[sel[-1]]: sel[-1]=i
    T=np.array([t[i] for i in sel]); K=np.round((T-T[0])/P)
    c1=np.polyfit(K,T,1); c2=np.polyfit(K,T,2)
    grad=2*c2[0]*K.max()/c1[0]  # relative change of the period over the ruler
    return c1[0]*10, np.std(T-np.polyval(c1,K)), len(T), grad, np.degrees(np.arctan2(u[1],u[0]))
HOLES={"IMG_025":[(505,525,210,3),(1490,500,200,3)],
       "IMG_026":[(320,470,112,2),(1130,420,118,2)],
       "IMG_027":[(995,482,30,0.5),(505,537,30,0.5),(1500,413,30,0.5)],
       "IMG_028":[(305,475,52,1),(905,382,55,1),(1510,322,52,1)]}
def edge_pts(img, xc, yc, R, nray=360):
    pts=[]
    for ph in np.linspace(0,2*np.pi,nray,endpoint=False):
        r=np.arange(0.55*R,1.45*R,0.25); x=xc+r*np.cos(ph); y=yc+r*np.sin(ph)
        if x.min()<1 or y.min()<1 or x.max()>1918 or y.max()>1078: continue
        p=ndimage.map_coordinates(img,[y,x],order=1)
        g=np.gradient(p)            # face (bright, outside) minus hole (darker, inside): rising outward
        k=int(np.argmax(g)); pts.append((xc+r[k]*np.cos(ph), yc+r[k]*np.sin(ph), g[k]))
    return np.array(pts)
def circ(p):
    f=lambda q: np.hypot(p[:,0]-q[0],p[:,1]-q[1])-q[2]
    q=optimize.least_squares(f,[p[:,0].mean(),p[:,1].mean(),np.hypot(p[:,0]-p[:,0].mean(),p[:,1]-p[:,1].mean()).mean()],loss="soft_l1",f_scale=2).x
    return q,f(q)
def ellipse(p,q0):
    f=lambda q: np.hypot(*(np.array([[np.cos(q[4]),np.sin(q[4])],[-np.sin(q[4]),np.cos(q[4])]])@np.array([p[:,0]-q[0],p[:,1]-q[1]]))/np.array([[q[2]],[q[3]]]))-1
    q=optimize.least_squares(f,[q0[0],q0[1],q0[2],q0[2],0.0],loss="soft_l1",f_scale=0.02).x
    return q


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    S = {}
    for f, ls in LINES.items():
        img = np.asarray(Image.open(D + f + ".JPG").convert("L"), float)
        S[f] = float(np.mean([scale(img, a, b)[0] for a, b in ls.values()]))
    rows = []
    for f,hs in HOLES.items():
        im=Image.open(D+f+".JPG").convert("RGB"); g=ndimage.gaussian_filter(np.asarray(im.convert("L"),float),1.5)
        dr=ImageDraw.Draw(im); s=S[f]
        for i,(x,y,R,Dn) in enumerate(hs):
            p=edge_pts(g,x,y,R)
            for _ in range(2):          # recentre on the fit
                q,_=circ(p[:,:2]); p=edge_pts(g,q[0],q[1],q[2])
            q,r=circ(p[:,:2]); keep=np.abs(r)<3*1.4826*np.median(np.abs(r))
            q,r=circ(p[keep,:2]); e=ellipse(p[keep,:2],q)
            a,b=sorted([abs(e[2]),abs(e[3])])[::-1]
            # area of the polygon traced by the edge points (in ray order)
            pp=p[:,:2]; A=0.5*abs(np.dot(pp[:,0],np.roll(pp[:,1],1))-np.dot(pp[:,1],np.roll(pp[:,0],1)))
            rad=np.hypot(pp[:,0]-q[0],pp[:,1]-q[1])
            row=dict(img=f,i=i+1,nominal=Dn,d_circle=2*q[2]/s,d_major=2*a/s,d_minor=2*b/s,d_area=2*np.sqrt(A/np.pi)/s,
                     d_min=2*np.percentile(rad,5)/s,d_max=2*np.percentile(rad,95)/s,rough=np.std(r)/s,pxmm=s)
            rows.append(row)
            dr.ellipse([q[0]-q[2],q[1]-q[2],q[0]+q[2],q[1]+q[2]],outline=(255,0,0),width=2)
            for X,Y,_ in p: dr.point((X,Y),fill=(0,255,255))
            dr.text((q[0]-20,q[1]-q[2]-25),f"{row['d_circle']:.2f} mm",fill=(255,0,0))
        im.save(OUT/f"fit_{f}.jpg",quality=90)

    summary = {}
    for Dn in sorted({r["nominal"] for r in rows}, reverse=True):
        d = np.array([r["d_circle"] for r in rows if r["nominal"] == Dn])
        summary[f"{Dn:g}"] = {"n": int(len(d)), "mean_mm": round(float(d.mean()), 3),
                              "sd_mm": round(float(d.std(ddof=1)), 3) if len(d) > 1 else None,
                              "range_mm": [round(float(d.min()), 3), round(float(d.max()), 3)]}
        print(f"nominal {Dn:>3g} mm: {d.mean():.2f} +- {d.std(ddof=1):.2f} mm (n {len(d)}; {d.min():.2f}-{d.max():.2f})")
    json.dump({"scale_px_per_mm": S, "holes": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in rows],
               "summary": summary}, open(DOC, "w"), indent=1)
    print(DOC)


if __name__ == "__main__":
    main()
