// everything is pulled round a point
// dur=.7 before=.5
vec3 cut(vec2 uv,float p){vec2 P=(uv-at)*vec2(aspect,1.);float r=length(P);float e=1.-abs(2.*p-1.);e*=e;float a=e*4.2*exp(-r*2.)*(p<.5?1.:-1.);float c=cos(a),s=sin(a);vec2 u=mat2(c,-s,s,c)*P*(1.-.45*e*exp(-r))/vec2(aspect,1.)+at;return mix(A(u),B(u),smoothstep(.42,.58,p))*(1.+.6*e*exp(-r*5.));}
