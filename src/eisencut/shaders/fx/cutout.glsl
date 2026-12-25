// the figure stands alone: its world goes dark and out of focus
// figure=1
vec3 fx(vec2 uv,float e){
  vec4 f=F(uv);vec3 b=vec3(0.);float W=0.;for(int i=0;i<28;i++){float a=float(i)*2.39996,r=.05*e*sqrt((float(i)+.5)/28.);vec2 u=uv+vec2(cos(a)/aspect,sin(a))*r;float w=1.02-F(u).a;b+=S(u)*w;W+=w;}
  b/=max(W,.01);float l=luma(b);b=mix(b,mix(vec3(l),col*l*1.6,.55),.8*e)*(1.-.62*e);
  float g=0.;for(int i=0;i<16;i++){float a=float(i)*2.39996,r=.045*sqrt((float(i)+.5)/16.);g+=F(uv+vec2(cos(a)/aspect,sin(a)+.25)*r).a/16.;}
  b*=1.-.35*e*g;return mix(b,S(uv)*(1.+.12*e),f.a);}
