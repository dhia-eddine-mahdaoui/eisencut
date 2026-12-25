// swoop: the camera dives in a curve and comes up in the next shot
// dur=.85 before=.36 family=camera dir=down
vec3 cut(vec2 uv,float p){
  float j=dither();vec3 s=vec3(0.);const int N=22;vec2 d=dir,n=vec2(-dir.y,dir.x);
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*dp*1.2,0.,1.),g=go(q);
    if(q<mid){vec2 m=-(d*1.55*g+n*.75*g*g)/vec2(aspect,1.)*vec2(aspect>1.?1.:aspect*1.,1.);s+=A(fold(cam(uv,vec2(.5),m,exp(1.0*g),-.85*g)));}
    else{float k=1.-g;vec2 m=(d*1.55*k-n*.75*k*k)/vec2(aspect,1.);s+=B(fold(cam(uv,vec2(.5),m,exp(.75*k),.85*k)));}
  }
  return s/float(N);}
