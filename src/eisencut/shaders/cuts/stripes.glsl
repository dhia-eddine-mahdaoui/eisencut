// flat colour bars sweep across, the next picture behind them
// dur=.55 before=.4
vec3 cut(vec2 uv,float p){vec2 d=normalize(dir+vec2(.001,0.));vec2 P=(uv-.5)*vec2(aspect,1.);float w=abs(d.x)*aspect+abs(d.y);float x=dot(P,d)/w+.5+.12*dot(P,d.yx*vec2(1.,-1.));float e=1.-pow(1.-p,2.2);float h=e*1.75-.12;
  if(x>h)return A(uv);if(x>h-.14)return col;if(x>h-.22)return col*.12+.01;if(x>h-.30)return vec3(.9);return B(uv+d*vec2(1./aspect,1.)*.12*pow(max(0.,1.-e),1.5));}
