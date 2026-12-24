// heat camera
vec3 fx(vec2 uv,float e){float l=clamp(gam(vec3(luma(S(uv)))).x,0.,1.);vec3 c=clamp(vec3(l*2.6-.55,l*2.4-1.15,sin(l*4.4)*.75+max(0.,l*4.-3.)),0.,1.);return mix(S(uv),lin(c),clamp(e,0.,1.));}
