// a bright line draws the next picture
// dur=.6 before=.45
vec3 cut(vec2 uv,float p){vec2 d=normalize(dir+vec2(.001,0.));float x=dot(uv-.5,d)/(abs(d.x)+abs(d.y))+.5;float h=p*1.2-.1;float b=exp(-pow((x-h)/.004,2.));float g=exp(-max(0.,h-x)*16.)*step(x,h);vec2 q=floor(uv*vec2(160.*aspect,160.));vec3 n=B((q+.5)/vec2(160.*aspect,160.));vec3 r=mix(B(uv),n*1.6+col*.15*step(.6,hash(q+floor(t*30.))),g);return (x>h?A(uv):r)+b*col*3.;}
