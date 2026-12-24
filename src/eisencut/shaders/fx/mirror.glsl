// left becomes right
vec3 fx(vec2 uv,float e){vec2 u=vec2(uv.x>.5?1.-uv.x:uv.x,uv.y);return mix(S(uv),S(u),step(.05,e));}
