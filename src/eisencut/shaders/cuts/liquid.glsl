// both pictures melt into each other
// dur=.9 before=.45
vec3 cut(vec2 uv,float p){vec2 q=vec2(uv.x*aspect,uv.y)*2.2;vec2 n=vec2(fbm(q+seed*9.+p),fbm(q+seed*9.+7.3-p))-.5;float e=sin(p*PI);float k=smoothstep(.36,.64,p+(fbm(q*1.4+n*2.)-.5)*1.1*e);vec3 a=A(uv+n*e*.42),b=B(uv-n*e*.42*(1.-p));return mix(a,b,k)*(1.+.35*k*(1.-k)*4.*e);}
