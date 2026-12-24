// a curved screen with glowing lines
vec3 fx(vec2 uv,float e){vec2 c=uv-.5;vec2 u=c*(1.+e*.16*dot(c,c)*2.)+.5;if(u.x<0.||u.y<0.||u.x>1.||u.y>1.)return vec3(0.);vec3 s=S(u);float l=.72+.28*cos(u.y*1130.);vec3 m=.85+.3*cos(vec3(0.,2.1,4.2)+gl_FragCoord.x*2.09);return mix(s,s*l*m*1.35,clamp(e,0.,1.));}
