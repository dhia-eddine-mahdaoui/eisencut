// through a person: the figure is a door, the next shot lies behind it
// dur=.95 before=.45 family=through figure=1 needs=figure without=push
vec3 cut(vec2 uv,float p){
  float j=dither();vec3 s=vec3(0.);const int N=18;vec2 c=boxA.xy;
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*dp*1.2,0.,1.),f=pow(clamp(q/.72,0.,1.),2.3),Z=exp(2.5*f);
    vec2 m=(vec2(.5)-c)*min(1.,f*2.2);vec2 u=cam(uv,c,m,Z,-.05*f);float a=FA(fold(u)).a;
    float g=go(q);vec3 b=B(fold(cam(uv,to,vec2(0.),exp(-.12*(1.-g)),0.)));
    float open=smoothstep(.03,.30,q);vec3 o_=A(fold(u));
    float rim=0.;vec2 px=vec2(.006/aspect,.006);rim=abs(a-FA(fold(u+px)).a)+abs(a-FA(fold(u-px)).a);
    vec3 in_=mix(o_,b,open);vec3 c1=mix(o_*(1.-.5*open),in_,a)+b*rim*.55*open;
    s+=mix(c1,b,smoothstep(.50,.72,q));
  }
  return s/float(N);}
