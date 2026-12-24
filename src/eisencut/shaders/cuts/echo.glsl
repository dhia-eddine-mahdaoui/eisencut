// the leaving shot rushes past in ghosted copies
// dur=.55 before=.5
vec3 cut(vec2 uv,float p){float e=p<.5?pow(p*2.,2.4):pow((1.-p)*2.,2.4);vec3 c=vec3(0.);float W=0.;for(int i=0;i<6;i++){float k=float(i)/5.;float z=p<.5?1.-e*.62*k:1.+e*.55*k;vec2 u=at+(uv-at)*z;float w=1.-.12*float(i);c+=(p<.5?A(u):B(u))*w;W+=w;}return c/W*(1.+e*.5);}
