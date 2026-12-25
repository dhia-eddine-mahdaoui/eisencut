// the figure crosses the frame close to the camera and leaves the next shot behind it
// dur=.7 before=.5 family=figure figure=1 clean=1 needs=figure without=whip dir=left
vec3 cut(vec2 uv,float p){
  float j=dither();vec3 w=vec3(0.);vec4 f=vec4(0.);const int N=18;float sd=dir.x>0.?1.:-1.;vec2 c=boxA.xy;float big=log(max(1.15,1.5/max(boxA.z,.15)));
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*dp,0.,1.);float x=ease(-.25,1.05,q);
    float cx=q<mid?mix(c.x,.5,pow(q/mid,2.2)):.5+sd*1.25*(1.-pow(1.-(q-mid)/(1.-mid),2.));               // where the figure is now
    float z=exp(big*smoothstep(0.,mid,q)*(1.+.25*max(0.,q-mid)));
    vec2 m=vec2(cx-c.x,(.52-c.y)*smoothstep(0.,mid,q));vec2 u=cam(uv,c,m,z,sd*.05*x);f+=FA(u)*within(vec2(u.x,min(u.y,.5)),vec2(uv.x,min(u.y,.5)));
    float g=go(q);vec3 a=WA(fold(cam(uv,vec2(.5),vec2(sd*.30*g,0.),1.+.1*g,0.))),b=B(fold(cam(uv,vec2(.5),vec2(-sd*.22*(1.-g),0.),1.,0.)));
    float open=smoothstep(mid*.55,mid,q),edge=mix(sd>0.?-.2:1.2,cx,open);w+=mix(a,b,sd>0.?smoothstep(edge+.03,edge-.03,uv.x):smoothstep(edge-.03,edge+.03,uv.x));
  }
  w/=float(N);f/=float(N);f.rgb*=1.-.6*smoothstep(0.,mid,p);return over(w,f);}
