// zoom through: one long rush from subject to subject, sharp in the middle
// dur=.72 before=.34 family=camera dir=up
vec3 cut(vec2 uv,float p){
  float j=dither();vec3 s=vec3(0.);const int N=22;float v=0.,h=.04;v=clamp((go(p+h)-go(p-h))/(2.*h)/3.4,0.,1.);
  vec2 q0=(uv-.5)*vec2(aspect,1.);vec2 u0=.5+q0*(1.-.22*v*dot(q0,q0))/vec2(aspect,1.);                 // the lens bulges with the speed
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*dp*1.35,0.,1.),g=go(q);
    if(q<mid){vec2 m=(vec2(.5)-at)*smoothstep(0.,.8,g/half_())*.8;s+=A(fold(cam(u0,at,m,exp(2.9*g*amount),0.)));}
    else s+=B(fold(cam(u0,to,vec2(0.),exp(-1.25*(1.-g)*amount),0.)));
  }
  return s/float(N)*(1.+.30*v);}
