// bands open one after another at any angle
// dur=.6 before=.45
vec3 cut(vec2 uv,float p){vec2 d=normalize(dir+vec2(.001,.0));vec2 P=(uv-.5)*vec2(aspect,1.);float x=dot(P,d.yx*vec2(1.,-1.))*(6.+floor(seed*7.))+.5;float i=floor(x),f=fract(x);
  float q=clamp(p*1.7-.7*hash(vec2(i,seed*31.)),0.,1.);q=1.-pow(1.-q,3.);vec2 u=uv+d*(1.-q)*.35*vec2(1./aspect,1.);float k=step(abs(f-.5),q*.5);return mix(A(uv+d*q*.05),B(u)*(1.+1.5*(1.-q)),k);}
