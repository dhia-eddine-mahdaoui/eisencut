// one figure turns into the next: it is carried over, takes the other's place and changes there
// dur=1.05 before=.42 family=figure figure=3 clean=3 needs=figures without=match
// Heads are laid on each other with place, size and tilt, so the face changes and nothing jumps.
vec2 onto(vec2 u,vec4 own,vec4 now){vec2 q=(u-now.xy)*vec2(aspect,1.);float r=now.w-own.w,s=sin(r),k=cos(r);q=vec2(k*q.x+s*q.y,k*q.y-s*q.x)*own.z/now.z;return own.xy+q/vec2(aspect,1.);}
vec3 cut(vec2 uv,float p){
  float j=dither();vec3 w=vec3(0.);vec4 f=vec4(0.);const int N=14;vec2 mv=boxB.xy-boxA.xy;
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*dp,0.,1.),g=go(q),e=ease(.02,mid+.16,q);
    vec4 now=vec4(mix(boxA.xy,boxB.xy,e),exp(mix(log(boxA.z),log(boxB.z),e)),mix(boxA.w,boxB.w,e));
    vec2 u=onto(uv,boxA,now);f+=FA(u)*within(u,uv);
    w+=q<mid?WA(fold(cam(uv,vec2(.5),mv*.6*g,exp(.5*g),0.))):WB(fold(cam(uv,vec2(.5),-mv*.3*(1.-g),exp(.30*(1.-g)),0.)));
  }
  w/=float(N);f/=float(N);
  vec3 L=vec3(0.);for(int i=0;i<5;i++)L+=B(vec2(.1+.2*float(i),.35))/5.;float on=smoothstep(mid-.04,mid+.06,p);f.rgb*=mix(vec3(1.),clamp(L/max(luma(L),.02),.6,1.6),on*.5);
  // the change begins between the eyes and is through in a few frames
  float d=length((uv-boxB.xy)*vec2(aspect,1.))/max(boxB.z,.1);float k=smoothstep(0.,.13,p-mid-.13-.07*min(d,1.6)+.05*(noise(uv*vec2(aspect,1.)*9.+seed)-.5));
  float edge=k*(1.-k)*4.*f.a;return mix(over(w,f),B(uv),k)*(1.+.25*edge);}
