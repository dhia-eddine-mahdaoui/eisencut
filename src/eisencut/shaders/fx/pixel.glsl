// big soft pixels
vec3 fx(vec2 uv,float e){float n=mix(300.,54.,clamp(e,0.,1.));vec2 g=vec2(n*aspect,n);return S((floor(uv*g)+.5)/g);}
