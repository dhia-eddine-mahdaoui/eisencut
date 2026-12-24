// the old picture is torn away like paper
// dur=.7 before=.4
vec3 cut(vec2 uv,float p){float x=uv.x+(uv.y-.5)*.16;float j=.030*(fbm(vec2(uv.y*7.,seed*9.))-.5)*2.+.008*(noise(vec2(uv.y*90.,seed))-.5);float m=.5+j;float g=pow(p,1.7)*.75;float L=m-g,R=m+g+.012;
  vec2 u=uv;if(x<L){u.x+=g*1.0;u.y+=g*.05;return A(u);}if(x>R){u.x-=g*1.0;u.y-=g*.05;return A(u);}float e=min(x-L,R-x);float w=.010+.012*noise(vec2(uv.y*40.,seed*3.));if(e<w&&p<.96)return vec3(.82,.80,.75)*(.75+.35*noise(uv*vec2(500.,300.)));return B(uv+vec2(0.,(1.-p)*.03))*(.55+.45*smoothstep(w,w+.07,e));}
