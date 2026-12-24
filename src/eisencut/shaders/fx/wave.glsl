// under water
vec3 fx(vec2 uv,float e){vec2 u=uv+vec2(sin(uv.y*13.+t*2.4)*.006+sin(uv.y*31.-t*3.1)*.002,sin(uv.x*11.+t*1.7)*.006)*e;return S(u);}
