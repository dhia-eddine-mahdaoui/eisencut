// the picture folds into a kaleidoscope and opens as the next
// dur=.7 before=.5
vec3 cut(vec2 uv,float p){float e=sin(p*PI);vec2 P=(uv-.5)*vec2(aspect,1.);float r=length(P),a=atan(P.y,P.x)+e*1.2;float n=6.;float w=6.28318/n;float b=abs(mod(a,w)-w*.5);vec2 Q=r*(1.-.35*e)*vec2(cos(b),sin(b));vec2 u=mix(uv,Q/vec2(aspect,1.)+.5,smoothstep(0.,.35,e));float k=smoothstep(.45,.55,p+.12*(fract(a/w)-.5));return mix(A(u),B(u),k)*(1.+e*.35);}
