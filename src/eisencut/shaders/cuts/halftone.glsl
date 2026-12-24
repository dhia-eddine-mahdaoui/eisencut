// the next picture grows in through printed dots
// dur=.7 before=.4
vec3 cut(vec2 uv,float p){float n=46.;mat2 R=mat2(.8,-.6,.6,.8);vec2 g=R*vec2(uv.x*aspect,uv.y)*n;vec2 c=(transpose(R)*(floor(g)+.5)/n)/vec2(aspect,1.);float l=gam(vec3(luma(B(c)))).x;
  float r=length(fract(g)-.5);float s=clamp(p*2.1-(1.-l)*.7-.15,0.,1.4)*.78;return mix(A(uv),B(uv),1.-smoothstep(s-.07,s+.02,r));}
