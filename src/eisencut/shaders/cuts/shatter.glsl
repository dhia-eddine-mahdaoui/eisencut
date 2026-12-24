// the frame breaks and falls
// dur=.8 before=.35
vec3 cut(vec2 uv,float p){vec2 g=vec2(uv.x*aspect,uv.y)*6.;vec2 b=vec2(0.);float d1=9.,d2=9.;for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){vec2 i=floor(g)+vec2(x,y);vec2 c=i+hash2(i+seed*13.);float d=length(g-c);if(d<d1){d2=d1;d1=d;b=c;}else if(d<d2)d2=d;}
  vec2 c=b/6./vec2(aspect,1.);float w=length((c-at)*vec2(aspect,1.));float q=clamp((p-.10-w*.32)/.55,0.,1.);float h=hash(b);vec2 u=uv-vec2((c.x-at.x)*q*.7,q*q*(1.1+h));u=c+(u-c)*(1.+q*1.2);float crack=smoothstep(.0,.05,d2-d1);float hit=smoothstep(0.,.08,p);
  vec3 a=A(u)*(1.+.7*(h-.5)*hit);a=mix(a*vec3(2.2),a,mix(1.,crack,hit));bool in_=u.x>0.&&u.x<1.&&u.y>0.&&u.y<1.&&q<.98;return mix(B(uv),a,in_?1.-smoothstep(.75,1.,q):0.);}
