// the shot comes apart in depth: figure and world leave at different speeds, the next pair arrives the same way
// dur=.95 before=.38 family=figure figure=3 clean=3 needs=figures without=whip dir=left
vec3 cut(vec2 uv,float p){
  float j=dither();vec3 w=vec3(0.);vec4 f=vec4(0.);const int N=16;vec2 d=dir;float z0=1.12;
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*dp,0.,1.),g=go(q);
    if(q<mid){float k=g/half_();w+=WA(fold(cam(uv,vec2(.5),d*1.0*g,1.+.05*k,0.)));vec2 u=cam(uv,boxA.xy,d*1.9*g,1.+.35*g,.03*g);f+=FA(u)*within(u,uv);}
    else{float k=1.-g;w+=WB(fold(cam(uv,vec2(.5),-d*.95*k,1.+.05*k,0.)));vec2 u=cam(uv,boxB.xy,-d*1.55*k,1.+.45*k,-.03*k);f+=FB(u)*within(u,uv);}
  }
  return over(w/float(N),f/float(N));}
