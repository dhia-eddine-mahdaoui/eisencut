// one flat colour in the light, black in the dark; color sets it
vec3 fx(vec2 uv,float e){float l=gam(vec3(luma(S(uv)))).x;vec3 c=mix(vec3(.01),gam(col),smoothstep(.12,.72,l));c=mix(c,vec3(1.),smoothstep(.80,1.,l)*.8);return mix(S(uv),lin(c),clamp(e,0.,1.));}
