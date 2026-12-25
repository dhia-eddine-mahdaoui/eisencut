// a line of light round the figure
// figure=1
vec3 fx(vec2 uv,float e){
  vec4 f=F(uv);float near=0.,wide=0.;vec2 q=vec2(1./aspect,1.);
  for(int i=0;i<24;i++){float a=float(i)*.2618;vec2 d=vec2(cos(a),sin(a))*q;near=max(near,F(uv+d*.0045).a);}
  for(int i=0;i<32;i++){float a=float(i)*2.39996,r=.055*sqrt((float(i)+.5)/32.);wide+=F(uv+vec2(cos(a),sin(a))*q*r).a*(1.-r/.075)/32.;}
  float line=clamp(near-f.a,0.,1.);vec3 c=S(uv);return c+(1.-f.a)*col*e*(line*1.5+wide*wide*2.6)+f.a*col*e*.22*smoothstep(.62,.25,wide*1.7);}
