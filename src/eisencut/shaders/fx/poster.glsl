// flat colour steps
vec3 fx(vec2 uv,float e){vec3 g=gam(S(uv));float l=max(luma(g),.001);float n=5.;float q=(floor(l*n+.35)+.15)/n;vec3 c=g/l*q;c=mix(vec3(luma(c)),c,1.35);return mix(S(uv),lin(clamp(c,0.,1.)),clamp(e,0.,1.));}
