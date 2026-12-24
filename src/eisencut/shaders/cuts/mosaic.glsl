// pixels grow, swap, and shrink
// dur=.6 before=.5
vec3 cut(vec2 uv,float p){float e=1.-abs(2.*p-1.);float n=mix(260.,9.,pow(e,.55));vec2 g=vec2(n*aspect,n);vec2 u=(floor(uv*g)+.5)/g;float k=step(hash(floor(uv*g)+seed),smoothstep(.35,.65,p));return mix(A(u),B(u),k);}
