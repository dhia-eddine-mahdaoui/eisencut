// the figure stays while the world behind it changes, then it passes the camera
// dur=1.15 before=.3 family=figure figure=1 clean=1 needs=figure without=push
vec3 cut(vec2 uv,float p){
  float j=dither();vec3 w=vec3(0.);vec4 f=vec4(0.);const int N=16;float h=half_();vec2 c=boxA.xy;float sd=c.x<.5?-1.:1.;
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*dp,0.,1.),g=go(q);
    if(q<mid)w+=WA(fold(cam(uv,vec2(.5),vec2(-sd*.55*g,0.),exp(.55*g),0.)));
    else w+=B(fold(cam(uv,vec2(.5),vec2(sd*.20*(1.-g),0.),exp(.42*(1.-g)),0.)));
    // the figure: hardly moves at first, then comes past us
    float z=.10*smoothstep(0.,mid,q)+1.5*pow(clamp((q-mid)/(1.-mid),0.,1.),1.9);
    vec2 m=vec2(sd*(.02*q+1.75*pow(clamp((q-mid)/(1.-mid)*1.06,0.,1.),2.1)),.10*pow(clamp((q-mid)/(1.-mid),0.,1.),2.));
    vec2 u=cam(uv,c,m,exp(z),sd*.10*pow(clamp((q-mid)/(1.-mid),0.,1.),2.));f+=FA(u)*within(u,uv);
  }
  w/=float(N);f/=float(N);float y=clamp((p-mid)/(1.-mid),0.,1.);
  // the new place throws its light on the figure
  vec3 L=vec3(0.);for(int i=0;i<5;i++)L+=B(vec2(.1+.2*float(i),.35))/5.;float on=smoothstep(mid-.03,mid+.05,p);vec3 tint=L/max(luma(L),.02);
  f.rgb*=mix(vec3(1.),clamp(tint,.55,1.7)*clamp((luma(L)+.06)/.24,.5,1.25),on*.6);f.rgb*=1.-.55*y;
  f*=1.-smoothstep(.86,.99,y);return over(w,f);}
