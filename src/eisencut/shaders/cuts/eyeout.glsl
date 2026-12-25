// out of the eye: the old scene shrinks into the pupil of whoever comes next
// dur=.95 before=.22 family=through needs=eye_in without=pull
vec3 cut(vec2 uv,float p){
  float L=log(1.15*length(vec2(aspect,1.))*.5/max(rad,.004)),j=dither();vec3 s=vec3(0.);const int N=20;float wide=min(dp*1.5,.07);
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*wide,0.,1.);
    float f=pow(1.-clamp((q-.10)/.90,0.,1.),3.6),Z=exp(L*f);
    vec2 m=(vec2(.5)-at)*(1.-exp(-3.2*f*L/2.));vec2 e=(uv-at-m)*vec2(aspect,1.);float R=rad*Z,r=length(e)/R;
    vec3 b=B(fold(cam(uv,at,m,Z,-.10*f)));
    float small=min(1.,max(2.05*R,.02));float bend=smoothstep(.2,.55,q)*.45;vec2 v=e*(1.+bend*r*r)/small;
    vec3 a=A(fold(vec2(.5)+v/vec2(aspect,1.)))*mix(1.,.6,smoothstep(.25,.6,q));
    b*=1.-.5*(1.-smoothstep(.2,.5,q))*smoothstep(2.6,.9,r);
    a=mix(a,b*.35+a*.6,smoothstep(.30,.6,q));float k=(1.-smoothstep(.45,1.0,r))*(1.-smoothstep(.45,.78,q));k=max(k,1.-smoothstep(.10,.2,q));
    s+=mix(b,a,k);
  }
  return s/float(N);}
