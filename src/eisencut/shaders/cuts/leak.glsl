// warm light floods the frame and leaves the next scene
// dur=.9 before=.5
vec3 cut(vec2 uv,float p){float e=sin(p*PI);float n=fbm(vec2(uv.x*1.1+p*1.4+seed*7.,uv.y*.6-p));float x=dir.x<0.?1.-uv.x:uv.x;float f=smoothstep(.15,1.,e*1.35-abs(x-p)*.9+n*.55-.25);vec3 c=mix(A(uv),B(uv),smoothstep(.38,.62,p));return c*(1.+f*.8)+f*mix(col*vec3(1.,.3,.1),vec3(1.,.8,.5),f*n*1.6)*1.1;}
