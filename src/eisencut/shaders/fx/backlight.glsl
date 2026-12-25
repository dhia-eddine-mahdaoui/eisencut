// light breaks round the figure from behind
// figure=1
vec3 fx(vec2 uv,float e){
  vec2 L=at+vec2(.0,-.06);vec2 d=L-uv;float j=hash(gl_FragCoord.xy+seed*31.),s=0.,W=0.;
  for(int i=0;i<28;i++){float k=(float(i)+j)/28.;vec2 u=uv+d*k*.92;float w=exp(-2.1*k);vec2 q=(u-L)*vec2(aspect,1.);float src=1./(1.+46.*dot(q,q));s+=(1.-F(u).a)*src*w;W+=w;}
  s/=W;vec4 f=F(uv);float g=0.;for(int i=0;i<12;i++){float a=float(i)*2.39996,r=.03*sqrt((float(i)+.5)/12.);g+=F(uv+vec2(cos(a)/aspect,sin(a))*r).a/12.;}
  vec3 c=S(uv);vec3 lit=mix(vec3(1.),col,.75);return c*(1.-.30*e*f.a)+lit*e*s*(1.-f.a)*2.6+lit*e*f.a*(1.-g)*1.5+lit*e*s*.35*f.a;}
