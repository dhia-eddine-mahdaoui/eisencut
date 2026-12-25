// the figure leaves copies of itself behind
// figure=1
vec3 fx(vec2 uv,float e){
  vec3 c=S(uv);vec4 f=F(uv);vec3 b=c;float side=at.x<.5?1.:-1.;
  for(int i=4;i>0;i--){float k=float(i);vec2 u=at+(uv-at-vec2(side*.085*k*e,0.))/(1.+.035*k*e);vec4 g=F(u);float o=(.62-.11*k)*min(1.,e*1.4);vec3 tint=mix(vec3(1.),col,.25+.16*k);b=mix(b,g.rgb/max(g.a,1e-3)*tint*(1.-.10*k),g.a*o);}
  return mix(b,c,f.a);}
