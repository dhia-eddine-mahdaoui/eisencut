// mirrored round the centre
vec3 fx(vec2 uv,float e){vec2 P=(uv-.5)*vec2(aspect,1.);float a=atan(P.y,P.x)+t*.12,r=length(P);float w=1.0472;a=abs(mod(a,w)-w*.5);vec2 u=r*vec2(cos(a),sin(a))/vec2(aspect,1.)*.9+.5;return mix(S(uv),S(u),smoothstep(0.,.25,e));}
