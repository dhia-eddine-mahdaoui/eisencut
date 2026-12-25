// into the eye: the camera dives into the pupil and the next shot is already in there
// dur=1.05 before=.52 family=through needs=eye without=push
// The eye and what is seen in it are two depths: the reflection grows more slowly than the iris that frames it.
vec3 cut(vec2 uv,float p){
  float L=log(1.15*length(vec2(aspect,1.))*.5/max(rad,.004)),j=dither();vec3 s=vec3(0.);const int N=20;
  float wide=min(dp*1.5,.07);
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*wide,0.,1.);
    float f=pow(clamp(q/.70,0.,1.),2.7),Z=exp(L*f);                    // the eye itself
    vec2 m=(vec2(.5)-at)*(1.-exp(-3.2*f*L/2.));                        // it comes to the middle as it grows
    vec2 e=(uv-at-m)*vec2(aspect,1.);float R=rad*Z,r=length(e)/R;
    vec2 ua=cam(uv,at,m,Z,.10*f);vec3 a=A(fold(ua));
    // the reflection: bent by the round eye while the eye is small, a flat picture when we are through
    float g=clamp((q-.16)/.84,0.,1.),back=1.-pow(1.-g,3.4);float small=mix(max(2.1*R,.02),1.,smoothstep(.0,1.,back));small=max(small,min(1.,2.05*R));
    float bend=(1.-smoothstep(.3,.75,q))*.45;vec2 b=e*(1.+bend*r*r)/small;vec2 ub=vec2(.5)+b/vec2(aspect,1.);
    vec3 n=B(fold(ub));
    float in_=smoothstep(.10,.40,q)*(1.-smoothstep(.45,1.0,r));
    n=mix(a*.35+n*.6,n,smoothstep(.25,.58,q));                          // at first only a reflection on a dark iris
    a*=1.-.55*smoothstep(.35,.68,q)*smoothstep(2.6,.9,r);               // the rim darkens as we reach it
    float k=max(in_,smoothstep(.60,.74,q));
    s+=mix(a,n,k);
  }
  return s/float(N);}
