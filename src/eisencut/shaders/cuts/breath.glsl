// the light sinks and the next shot blooms out of the dark
// dur=.7 before=.38 family=light
vec3 cut(vec2 uv,float p){
  vec2 c=(uv-.5)*vec2(aspect,1.);float r=dot(c,c);
  if(p<mid){float x=p/mid;return A(uv)*exp2(-7.*x*x*(.75+.6*r));}
  float y=(p-mid)/(1.-mid);vec3 b=B(fold(cam(uv,vec2(.5),vec2(0.),1.+.05*pow(1.-y,3.),0.)));
  float up=-6.*pow(1.-y,5.)*(1.+r)+1.5*y*exp(-5.5*y)*2.2;return b*exp2(up);}
