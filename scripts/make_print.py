"""Draws the violet thumbprint: ridges are contour lines of a warped distance field."""
import cv2, numpy as np
from PIL import Image
r=np.random.default_rng(7); W,H=480,620; y,x=np.mgrid[0:H,0:W].astype(float); u=(x-W/2)/(W/2); v=(y-H*.46)/(H/2)
n=lambda s:cv2.GaussianBlur(r.normal(0,1,(H,W)),(0,0),s)*s*3.5
d=np.sqrt((u*1.12)**2+(v*.86+.10*u**2)**2)+.16*np.maximum(v,0)*np.abs(u)+.030*n(46)
ridge=np.sin(d*88+1.1*np.arctan2(v+.06,u))
edge=1-np.clip((np.sqrt(np.maximum((u/.93)**2+((y-H/2)/(H/2)/.95)**2+.05*n(30),0))-.86)/.13,0,1)
ink=1/(1+np.exp(-(ridge+.15+.35*n(3))*5))*edge*np.clip(.80+.30*n(22),.2,1)
a=np.zeros((H,W,4),np.uint8); a[...,:3]=(84,45,146); a[...,3]=(np.clip(ink,0,1)*235).astype(np.uint8)
Image.fromarray(a).resize((240,310),Image.LANCZOS).save('web/print.png')
