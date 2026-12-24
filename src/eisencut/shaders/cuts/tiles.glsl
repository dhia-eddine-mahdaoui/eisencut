// squares flip over from one point outwards
// dur=.7 before=.4
vec3 cut(vec2 uv,float p){float n=4.;vec2 g=vec2(uv.x*aspect,uv.y)*n;vec2 i=floor(g),f=fract(g)-.5;vec2 c=(i+.5)/n/vec2(aspect,1.);float d=length((c-at)*vec2(aspect,1.))/(aspect*.9);
  float q=clamp((p*1.75-d*.75),0.,1.);float w=abs(cos(q*PI));vec2 u=c+vec2(f.x/max(w,.02),f.y)/n/vec2(aspect,1.);if(abs(f.x)>.5*w)return A(uv)*.10;vec3 r=q<.5?A(u):B(u);return r*(.35+.65*w+.8*exp(-pow((q-.62)*9.,2.)));}
