// the film slips in the projector: frames race past vertically
// dur=.5 before=.5
vec3 cut(vec2 uv,float p){float e=p*p*(3.-2.*p);float n=3.;float y=uv.y+e*n*(dir.y<0.?-1.:1.);float s=6.*p*(1.-p);vec3 c=vec3(0.);for(int i=0;i<14;i++){float v=y+(float(i)/14.-.5)*s*.22;float k=floor(v);float f=fract(v);float bar=step(.018,f)*step(f,.982);vec2 u=vec2(uv.x,f);bool nb=e>.5?(k>=1.||k<=-1.):(abs(k)>=2.);c+=(nb?B(u):A(u))*bar;}return c/14.;}
