// the world burns out behind the figure, then everything is new
// dur=1.1 before=.72 family=light figure=1 needs=figure without=flash
vec3 cut(vec2 uv,float p){
  if(p>=mid){float y=(p-mid)/(1.-mid);vec3 b=B(uv);return b*(1.+3.2*exp(-6.5*y))+.10*exp(-9.*y);}
  float x=p/mid;vec2 u=cam(uv,boxA.xy,vec2(0.),1.+.10*x*x,0.);vec3 a=A(fold(u));vec4 f=FA(fold(u));
  float in_=f.a;for(int i=0;i<12;i++){float k=float(i)*.5236;in_=min(in_,FA(fold(u+.007*vec2(cos(k)/aspect,sin(k)))).a);}                 // a little inside its edge, so no trace of the old background comes along
  float g=0.;for(int i=0;i<16;i++){float k=float(i)*2.4,r=.075*sqrt((float(i)+.5)/16.);g+=FA(fold(u+r*vec2(cos(k)/aspect,sin(k)))).a/16.;}
  float n=fbm(uv*vec2(aspect,1.)*2.6+vec2(seed*7.,-x*.7));float h=smoothstep(.0,1.,x*1.7-.62*(1.-n)-.10);
  vec3 grey=vec3(luma(a));vec3 w=mix(a,grey,smoothstep(0.,.5,x));w=mix(w,vec3(1.15,1.13,1.10),h);
  vec3 body=f.rgb/max(f.a,1e-3)*(1.-.35*x)+vec3(1.1,1.08,1.05)*(1.-g)*.9*h;                             // light wraps round its edge
  return mix(w,body,mix(f.a,smoothstep(.15,.9,in_),smoothstep(0.,.5,h)));}
